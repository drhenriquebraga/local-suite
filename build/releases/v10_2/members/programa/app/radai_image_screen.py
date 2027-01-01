# -*- coding: utf-8 -*-
import json
import os
import sys
import threading
from radai_leitura_ativa import lendo_chave
import radai_cache_visor

import radai_image
import radai_web

POSICOES = (u"HFS", u"HFP", u"FFS", u"FFP")
TETO_PREVIA = 768
TETO_DE_PASTAS = 400
TETO_VOLUMES = 2
PASTA_DA_SERIE = u"IMAGEM"
INTERVALO_DO_MPR_MS = 450
SELO = u"JPEG/PNG"

_VOLUMES = {}
_TRAVA = threading.Lock()
_TRAVA_FICHAS = threading.Lock()
_FICHAS = {}
def _soltar_cache_visual():
    with _TRAVA:
        _VOLUMES.clear()
    with _TRAVA_FICHAS:
        _FICHAS.clear()


_CACHE_VISUAL = radai_cache_visor.CacheDoVisor(_soltar_cache_visual)


def _esc(t):
    return (str(t if t is not None else u"").replace(u"&", u"&amp;")
            .replace(u"<", u"&lt;").replace(u">", u"&gt;")
            .replace(u'"', u"&quot;"))


def serie_do_bilhete(b):
    import radai_thumbnail
    pasta, chave = radai_thumbnail.resolver(b)
    if not pasta:
        return None, u""
    r = radai_image.varrer(pasta)
    for s in r["series"]:
        if s["chave"] == chave:
            return s, pasta
    return None, pasta


@_CACHE_VISUAL.usar
def _ficha_visual(b, parar=None):
    import radai_thumbnail
    pasta, chave = radai_thumbnail.resolver(b)
    if not pasta:
        return None, ""
    assinatura = (pasta, chave, os.stat(pasta).st_mtime_ns)
    with lendo_chave(("ficha", b), parar):
        with _TRAVA_FICHAS:
            item = _FICHAS.get(b)
        if item and item[0] == assinatura:
            return item[1], pasta
        r = radai_image.varrer(pasta, parar=parar)
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")
        serie = next((s for s in r["series"] if s["chave"] == chave), None)
        if serie:
            with _TRAVA_FICHAS:
                if b not in _FICHAS and len(_FICHAS) >= 4:
                    _FICHAS.pop(next(iter(_FICHAS)))
                _FICHAS[b] = (assinatura, serie)
        return serie, pasta


def passo_da_previa(lado):
    return max(1, int(int(lado or 0) // TETO_PREVIA))


def selo_da_serie(s):
    """Muda quando uma imagem da pasta é trocada, mesmo com o mesmo nome."""
    import hashlib
    h = hashlib.sha256(repr((s.get("n"), s.get("dimensoes"))).encode())
    for a in s.get("arquivos") or ():
        try:
            st = os.stat(a["caminho"])
            h.update(repr((a["nome"], st.st_size, st.st_mtime_ns)).encode("utf-8", "replace"))
        except OSError:
            h.update(b"-")
    return h.hexdigest()[:16]


def ficha(pasta, s, b):
    desc = radai_image.descricao_sugerida(pasta, s["chave"])
    dims = (s.get("dimensoes") or [(0, 0)])[0]
    return {"bilhete": b, "chave": s["chave"], "descricao": desc, "n": s["n"],
            "matriz": u" / ".join(u"%dx%d" % d for d in s["dimensoes"]),
            "uniforme": s["uniforme"], "como_ordenou": s["como_ordenou"],
            "passo_previa": passo_da_previa(max(dims)), "selo": selo_da_serie(s),
            "sugestoes": radai_image.sugestoes(s, desc)}


def series_da_arvore(pasta, teto=TETO_DE_PASTAS, parar=None):
    import radai_dicom
    import radai_thumbnail
    fora, vistas, ignorados = [], 0, 0
    for raiz, dirs, arqs in os.walk(pasta):
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")
        dirs[:] = sorted(d for d in dirs if not radai_dicom.pasta_pulada(d))
        vistas += 1
        if vistas > teto:
            break
        if not any(a.lower().endswith(radai_image.EXTENSOES) for a in arqs):
            continue
        r = radai_image.varrer(raiz, nomes=arqs, parar=parar)
        ignorados += len([n for n, _m in r["ignorados"]
                          if str(n).lower().endswith(radai_image.EXTENSOES)])
        for s in r["series"]:
            fora.append(ficha(raiz, s, radai_thumbnail.bilhete(raiz, s["chave"])))
    return fora, ignorados


def para_a_grade(f):
    return {"imagem": True, "bilhete": f["bilhete"], "descricao": f["descricao"],
            "modalidade": SELO, "cortes": f["n"], "n": f["n"],
            "matriz": f["matriz"], "uniforme": f["uniforme"],
            "como_ordenou": f["como_ordenou"], "passo_previa": f["passo_previa"],
            "sugestoes": f["sugestoes"], "selo": f["selo"]}


def geometria_do_pedido(c):
    g = dict(c.get("geometria") or {})
    esp = g.get("espacamento_mm") or [0, 0]
    try:
        er, ec = float(esp[0] or 0), float(esp[1] or 0)
    except Exception:
        er = ec = 0.0

    def _f(nome):
        try:
            return float(g.get(nome) or 0)
        except Exception:
            return 0.0
    fora = {"espacamento_mm": (er, ec) if (er > 0 and ec > 0) else None,
            "espessura_mm": _f("espessura_mm") if _f("espessura_mm") > 0 else None,
            "orientacao": str(g.get("orientacao") or "") or None,
            "posicao_paciente": str(g.get("posicao_paciente") or "") or None,
            "primeiro_corte_mm": _f("primeiro_corte_mm")}
    entre = _f("entre_cortes_mm")
    if entre > 0:
        fora["entre_cortes_mm"] = entre
    if g.get("ordem_invertida") is True:
        fora["ordem_invertida"] = True
    fora["fonte"], fora["estimativa"] = fonte_da_escala(fora, g)
    return fora


def converter_do_pedido(s, destino, c):
    c = dict(c or {})
    # GUARDA: a escala e a conferência são das imagens que a pessoa viu; a pasta trocada depois disso não converte.
    if c.get("selo") and c["selo"] != selo_da_serie(s):
        raise radai_image.Recusa(IMAGENS_MUDARAM)
    return radai_image.converter(
        s, destino, geometria_do_pedido(c),
        modalidade=str(c.get("modalidade") or "MR"),
        como=str(c.get("como") or "sc"),
        descricao=str(c.get("descricao") or ""),
        aceitar=list(c.get("aceitar") or ()),
        quem=str(c.get("quem") or ""))


@_CACHE_VISUAL.usar
def _volume(b, parar=None):
    s, _pasta = _ficha_visual(b, parar)
    if s is None:
        return None, None, None
    arqs = s.get("arquivos") or []
    try:
        assinatura = (len(arqs), os.path.getmtime(arqs[0]["caminho"]),
                      os.path.getmtime(arqs[-1]["caminho"]))
    except Exception:
        assinatura = (len(arqs),)
    with lendo_chave(("volume", b), parar):
        with _TRAVA:
            guardado = _VOLUMES.get(b)
        if guardado and guardado[0] == assinatura:
            return s, guardado[1], guardado[2]
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")

        vol, passo = radai_image.volume(s, parar=parar)
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")
        with _TRAVA:
            _VOLUMES.pop(b, None)
            _VOLUMES[b] = (assinatura, vol, passo)
            while len(_VOLUMES) > TETO_VOLUMES:
                _VOLUMES.pop(next(iter(_VOLUMES)), None)
    return s, vol, passo


DONO_DA_ESCALA = "bridge-escala"
LADO_DA_ESCALA = 512
LADO_DA_FUSAO = 384
MINIMO_DE_CORTES_DA_TC = 10
TETO_DE_ESTIMATIVAS = 64

ESCOLHA_A_TC = u"Escolha a TC de simulação."
TC_SUMIU = u"A TC não está mais na pasta: escolha de novo."
NAO_E_TC = u"A série escolhida não é uma TC."
TC_SEM_GEOMETRIA = (u"A TC não tem orientação, espaçamento ou escala Hounsfield "
                    u"válidos.")
TC_DESIGUAL = u"A TC tem cortes faltando ou com distância desigual."
IMAGEM_SUMIU = u"A série de imagem não está mais na pasta: carregue de novo."
IMAGENS_MUDARAM = (u"As imagens da pasta mudaram depois de carregadas: carregue a "
                   u"pasta de novo e confira.")
CORTE_DA_TC_ILEGIVEL = u"Não consegui ler o corte %d da TC."
CORTE_DA_IMAGEM_ILEGIVEL = u"Não consegui ler o corte %d da imagem."
IMAGENS_DESIGUAIS = u"As imagens não têm todas o mesmo tamanho."
SEM_ORIENTACAO = u"Escolha a orientação da série antes de detectar."
DETECCAO_OCUPADA = (u"Já há uma detecção em andamento nesta estação: espere "
                    u"terminar ou cancele.")
DETECCAO_EM_OUTRA = (u"Já há uma detecção em andamento em outra série: espere "
                     u"terminar ou vá até ela para cancelar.")
DETECCAO_FALHOU = u"A detecção parou antes do fim."
FASE_DE_LEITURA = u"Preparando a TC e a imagem"

_TRAVA_ESCALA = threading.Lock()
_ESCALA = {"job": None}
# GUARDA: detectar outra série não apaga a anterior; ela fica aqui sem as imagens, que se releem para a fusão.
_FEITAS = {}
TETO_DE_FEITAS = 12
_TRAVA_FUSAO = threading.Lock()
_ESTIMATIVAS = {}


def _soltar_pixels(menos=None):
    with _TRAVA_ESCALA:
        for job in list(_FEITAS.values()) + [_ESCALA["job"]]:
            if job and job is not menos and job["fim"]:
                job["cortes"] = job["tc"] = None


def _soltar_escala():
    _soltar_pixels()


def _esquecer_escala(j):
    with _TRAVA_ESCALA:
        _FEITAS.pop(j, None)
        if (_ESCALA["job"] or {}).get("j") == j and _ESCALA["job"]["fim"]:
            _ESCALA["job"] = None


_CACHE_DA_ESCALA = radai_cache_visor.CacheDoVisor(_soltar_escala, prazo=1800)


def _tarefa_da_escala(j):
    j = str(j or "")
    with _TRAVA_ESCALA:
        job = _ESCALA["job"]
        return job if job and job["j"] == j else _FEITAS.get(j)


def conferir_tc(s):
    """Recusa o que não é TC com geometria inteira e cortes iguais; devolve os cortes na ordem da normal."""
    import numpy as np
    import radai_dicom
    if str(s.get("modalidade") or "").upper() != "CT" or s.get("captura"):
        raise radai_image.Recusa(NAO_E_TC)
    arqs = s.get("arquivos") or []
    if (len(arqs) < MINIMO_DE_CORTES_DA_TC
            or any(not radai_dicom._iop_valida(a.get("iop"))
                   or len(a.get("ipp") or ()) < 3 or None in a["ipp"]
                   or len([v for v in a.get("pixel_spacing") or () if v and v > 0]) < 2
                   or a.get("slope") is None or a.get("intercept") is None
                   or a.get("linhas") != arqs[0].get("linhas")
                   or a.get("colunas") != arqs[0].get("colunas") for a in arqs)):
        raise radai_image.Recusa(TC_SEM_GEOMETRIA)
    iop = np.array([a["iop"][:6] for a in arqs], float)
    ipp = np.array([a["ipp"][:3] for a in arqs], float)
    esp = np.array([a["pixel_spacing"][:2] for a in arqs], float)
    normal = np.cross(iop[0, :3], iop[0, 3:])
    normal /= np.linalg.norm(normal)
    if np.abs(iop - iop[0]).max() > 1e-3 or np.abs(esp - esp[0]).max() > 1e-3:
        raise radai_image.Recusa(TC_SEM_GEOMETRIA)
    ordem = np.argsort(ipp @ normal)
    ipp = ipp[ordem]
    andou = ipp[-1] - ipp[0]
    if np.linalg.norm(np.cross(andou, normal)) > .02 * np.linalg.norm(andou):
        raise radai_image.Recusa(TC_SEM_GEOMETRIA)
    passos = np.diff(ipp @ normal)
    passo = float((ipp[-1] - ipp[0]) @ normal) / (len(ipp) - 1)
    if passo <= 0 or np.abs(passos - passo).max() > .1 * passo:
        raise radai_image.Recusa(TC_DESIGUAL)
    return {"arquivos": [arqs[i]["caminho"] for i in ordem], "passo": passo,
            "iop": iop[0], "normal": normal, "origem": ipp[0], "espacamento": esp[0]}


def _corte_ilegivel(frase, corte, e):
    # GUARDA: só o número do corte e o tipo do erro; a mensagem da exceção pode trazer caminho com nome de paciente.
    sys.stderr.write("[bridge] escala: %s (%s)\n" % (frase % corte, type(e).__name__))
    return radai_image.Recusa(frase % corte)


def ler_tc(b, parar=None):
    """TC em HU, lida onde está."""
    import numpy as np
    import SimpleITK as sitk
    import radai_thumbnail
    pasta, uid = radai_thumbnail.resolver(b)
    s = radai_thumbnail._serie_do_bilhete(b, pasta, uid, parar) if pasta else None
    if s is None:
        raise radai_image.Recusa(TC_SUMIU)
    g = conferir_tc(s)
    vol = None
    for k, caminho in enumerate(g["arquivos"]):
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")
        try:
            hu = np.rint(radai_thumbnail._hu(radai_thumbnail._ler_corte(caminho)))
            if vol is None:
                vol = np.empty((len(g["arquivos"]),) + hu.shape, np.int16)
            vol[k] = np.clip(hu, -32768, 32767)
        except Exception as e:
            raise _corte_ilegivel(CORTE_DA_TC_ILEGIVEL, k + 1, e)
    img = sitk.GetImageFromArray(vol)
    r, c = (v / np.linalg.norm(v) for v in (g["iop"][:3], g["iop"][3:]))
    img.SetSpacing([float(g["espacamento"][1]), float(g["espacamento"][0]), g["passo"]])
    img.SetOrigin([float(v) for v in g["origem"]])
    img.SetDirection([float(v) for v in np.stack([r, c, g["normal"]], 1).ravel()])
    return img


def pilha_da_escala(serie, lado=LADO_DA_ESCALA, parar=None):
    """A série inteira em cinza, com média de blocos; devolve (cortes, pixels por bloco)."""
    import numpy as np
    arqs = serie.get("arquivos") or []
    if not arqs or not serie.get("uniforme", True):
        raise radai_image.Recusa(IMAGENS_DESIGUAIS)
    fora, passo = None, 1
    for k, a in enumerate(arqs):
        if parar and parar():
            raise InterruptedError("Leitura interrompida.")
        try:
            px = radai_image.ler_cinza(a["caminho"])
            if fora is None:
                passo = -(-max(px.shape) // int(lado))
                fora = np.empty((len(arqs), px.shape[0] // passo, px.shape[1] // passo),
                                np.uint8)
            alt, larg = fora.shape[1:]
            px = px[:alt * passo, :larg * passo].reshape(alt, passo, larg, passo)
            fora[k] = px.mean(axis=(1, 3)) + .5
        except Exception as e:
            raise _corte_ilegivel(CORTE_DA_IMAGEM_ILEGIVEL, k + 1, e)
    return fora, passo


def matriz_ajustada(matriz, forma, escala_mm, entre_mm, inverter=False):
    """Troca escala, distância e ordem sem tirar o centro da pilha do lugar."""
    import numpy as np
    m = np.array(matriz, float)
    centro = np.array([(forma[2] - 1) / 2., (forma[1] - 1) / 2., (forma[0] - 1) / 2.])
    meio = m[:3, :3] @ centro + m[:3, 3]
    alvo = (escala_mm, escala_mm, -entre_mm if inverter else entre_mm)
    for i, mm in enumerate(alvo):
        m[:3, i] *= float(mm) / np.linalg.norm(m[:3, i])
    m[:3, 3] = meio - m[:3, :3] @ centro
    return m


def _resumo_da_escala(job, r):
    """O que a tela mostra: a escala volta ao pixel do arquivo e já sai arredondada."""
    alt, larg = job["matriz_px"]
    campo = lambda mm: [round(larg * mm, 0), round(alt * mm, 0)]
    nota = lambda d: round(float(d.get("nota") or 0), 3)
    padrao = r.get("padrao") or {}
    padrao = {"nota": nota(padrao), "encaixa": bool(padrao.get("encaixa")),
              "perto": bool(padrao.get("perto")),
              "escala_mm": job["escala"], "espacamento_mm": job["entre"],
              "campo_mm": campo(job["escala"])}
    achado = r.get("achado")
    if achado:
        mm = round(float(achado["escala_mm"]) / job["passo"], 4)
        achado = {"escala_mm": mm, "espacamento_mm": round(float(achado["espacamento_mm"]), 2),
                  "invertida": int(achado.get("ordem") or 1) < 0, "campo_mm": campo(mm),
                  "nota": nota(achado),
                  "incerteza": {k: round(float(v), 1) for k, v in
                                (achado.get("incerteza") or {}).items() if v is not None}}
    planos = None
    if achado and r.get("matriz") is not None:
        nomes = radai_image.PLANOS_DO_MPR[job["plano"]]
        planos = [{"nome": nome, "n": int(n)} for nome, n in zip(
            (job["plano"], nomes["linha"], nomes["coluna"]), job["cortes"].shape)]
    return {"confiavel": bool(r.get("confiavel")) and planos is not None,
            "motivo": str(r.get("motivo") or ""), "padrao": padrao, "achado": achado,
            "fraco": bool((r.get("achado") or {}).get("fraco")), "planos": planos}


@_CACHE_DA_ESCALA.usar
def _detectar_escala(job, serie, b_tc, anterior=None):
    import radai_queue_state as fila
    parar = job["parar"].is_set
    vez = False
    # GUARDA: a cancelada ainda fecha a rede e devolve a vez, que é do mesmo dono; só depois começa a nova.
    if anterior:
        anterior["fio"].join()
        anterior["cortes"] = anterior["tc"] = None

    def andar(fracao, texto):
        job["fracao"] = max(0., min(1., float(fracao or 0)))
        job["fase"] = str(texto or "")
    try:
        import radai_image_escala
        job["cortes"], job["passo"] = pilha_da_escala(serie, parar=parar)
        job["tc"] = ler_tc(b_tc, parar)
        job["tc_usada"] = {"cortes": int(job["tc"].GetSize()[2]),
                           "distancia_mm": round(float(job["tc"].GetSpacing()[2]), 2)}
        job["espera"] = True
        vez = fila.esperar_a_vez(DONO_DA_ESCALA, parar=parar)
        job["espera"] = False
        if not vez:
            raise InterruptedError("Leitura interrompida.")
        r = radai_image_escala.detectar(
            job["cortes"], job["tc"], plano=job["plano"],
            escala_mm=job["escala"] * job["passo"], espacamento_mm=job["entre"],
            progresso=andar, cancelar=parar)
        job["matriz"] = r.get("matriz")
        job["resultado"] = _resumo_da_escala(job, r)
        with _TRAVA_ESCALA:
            while len(_ESTIMATIVAS) >= TETO_DE_ESTIMATIVAS:
                _ESTIMATIVAS.pop(next(iter(_ESTIMATIVAS)))
            _ESTIMATIVAS[job["j"]] = dict(
                job["resultado"], segundos=r.get("segundos"), tc=job["tc_usada"],
                metodos=json.loads(json.dumps(r.get("metodos") or {}, default=str)))
    except radai_image.Recusa as e:
        job["erro"] = str(e)
    except Exception as e:
        if not parar():
            job["erro"] = DETECCAO_FALHOU
            # GUARDA: a mensagem da exceção pode trazer caminho com nome de paciente.
            sys.stderr.write("[bridge] a deteccao da escala parou: %s\n" % type(e).__name__)
    finally:
        if vez:
            fila.soltar_a_vez(DONO_DA_ESCALA)
        if parar() or not (job.get("resultado") or {}).get("planos"):
            job["cortes"] = job["tc"] = None
        job["espera"] = False
        job["fim"] = True


def _iniciar_escala(c, parar=None):
    b, b_tc = str(c.get("b") or ""), str(c.get("tc") or "")
    plano = str(c.get("orientacao") or "")
    if not b_tc:
        return {"erro": ESCOLHA_A_TC}
    if plano not in radai_image.ORIENTACOES:
        return {"erro": SEM_ORIENTACAO}
    serie, _pasta = _ficha_visual(b, parar)
    if serie is None:
        return {"erro": IMAGEM_SUMIU}
    selo = selo_da_serie(serie)
    if c.get("selo") and c["selo"] != selo:
        return {"erro": IMAGENS_MUDARAM}
    larg, alt = serie["dimensoes"][0]
    mod = "CT" if str(c.get("modalidade") or "").upper() == "CT" else "MR"
    job = {"j": os.urandom(8).hex(), "plano": plano, "b": b, "b_tc": b_tc, "selo": selo,
           "cortes": None, "tc": None,
           "matriz_px": (alt, larg), "parar": threading.Event(), "fim": False,
           "escala": round(radai_image.FOV_SUGERIDO_MM[mod] / max(larg, alt), 4),
           "entre": (radai_image.espessura_da_descricao(c.get("descricao"))
                     or radai_image.ESPESSURA_SUGERIDA_MM[mod]),
           "fracao": 0., "fase": FASE_DE_LEITURA, "espera": False, "erro": ""}
    with _TRAVA_ESCALA:
        atual = _ESCALA["job"]
        if atual and not atual["fim"] and not atual["parar"].is_set():
            return {"erro": DETECCAO_EM_OUTRA, "ocupada": atual["b"]}
        if atual and atual["fim"] and (atual.get("resultado") or {}).get("planos"):
            _FEITAS[atual["j"]] = atual
            while len(_FEITAS) > TETO_DE_FEITAS:
                _FEITAS.pop(next(iter(_FEITAS)))
        job["fio"] = threading.Thread(target=_detectar_escala, args=(job, serie, b_tc, atual), daemon=True)
        _ESCALA["job"] = job
        job["fio"].start()
    _soltar_pixels(menos=atual)
    return {"j": job["j"]}


def _com_pixels(job):
    """(imagens, TC) da detecção, relidas do disco quando saíram da memória."""
    with _TRAVA_FUSAO:
        cortes, tc = job["cortes"], job["tc"]
        if cortes is None or tc is None:
            serie, _pasta = _ficha_visual(job["b"])
            if serie is None or selo_da_serie(serie) != job["selo"]:
                raise radai_image.Recusa(IMAGENS_MUDARAM)
            _soltar_pixels(menos=job)
            job["cortes"], job["tc"] = cortes, tc = pilha_da_escala(serie)[0], ler_tc(job["b_tc"])
        return cortes, tc


def _fundir_escala(job, eixo, k, escala, entre, inverter):
    """Um PNG só, a TC em cima e a imagem embaixo: as duas metades são sempre do mesmo corte."""
    import numpy as np
    import radai_image_escala
    import radai_recon3d
    achado = job["resultado"]["achado"]
    cortes, volume_tc = _com_pixels(job)
    matriz = matriz_ajustada(job["matriz"], cortes.shape, escala * job["passo"],
                             entre, inverter != achado["invertida"])
    k = max(0, min(cortes.shape[eixo] - 1, k))
    imagem, tc = radai_image_escala.fundir(
        cortes, volume_tc, matriz, plano=job["plano"], indice=k, eixo=eixo,
        lado_px=LADO_DA_FUSAO)
    return radai_recon3d.para_png(np.vstack([tc, imagem]), 127.5, 255)


def fonte_da_escala(geometria, pedido):
    """A fonte só cita a TC quando a estimativa existe e a pessoa viu estes valores sobre ela."""
    with _TRAVA_ESCALA:
        d = _ESTIMATIVAS.get(str(pedido.get("deteccao") or ""))
    esp = geometria.get("espacamento_mm")
    if not d or not d.get("planos") or pedido.get("vista_na_tc") is not True or not esp:
        return "operador", None
    a = d["achado"]
    entre = geometria.get("entre_cortes_mm") or geometria.get("espessura_mm") or 0
    igual = (abs(esp[0] - a["escala_mm"]) < 1e-4 and abs(entre - a["espacamento_mm"]) < .01
             and bool(geometria.get("ordem_invertida")) == a["invertida"])
    return ("tc" if igual else "tc_ajustada",
            {k: d.get(k) for k in ("confiavel", "motivo", "padrao", "achado", "tc", "segundos",
                                   "metodos")})


BORDAS_DA_FUSAO = dict(radai_image.BORDAS_DO_MPR, axial={
    "cima": u"anterior", "baixo": u"posterior",
    "esquerda": u"direita do paciente", "direita": u"esquerda do paciente"})

CSS = u"""
.im-ajuste{display:grid;grid-template-columns:minmax(260px,.9fr) minmax(0,1.3fr);gap:18px;
 align-items:start}
.dc-diag-serie .im-ajuste{grid-template-columns:1fr}
@media (max-width:960px){.im-ajuste{grid-template-columns:1fr}}
.im-campos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
@media (max-width:620px){.im-campos{grid-template-columns:1fr}}
.im-campo.largo{grid-column:1/-1}
.im-campo label{display:block;font-size:11.5px;color:var(--text-dim);margin-bottom:3px}
.im-campo label b{color:var(--perigo);font-weight:700}
.im-campo input,.im-campo select{width:100%;box-sizing:border-box;
 padding:7px 9px;border-radius:var(--r-md);border:1px solid var(--line-strong);
 background:var(--panel-2);color:var(--text);font-size:12.5px}
.im-campo input:focus,.im-campo select:focus{outline:none;border-color:var(--accent)}
.im-campo input.vazio{border-color:var(--perigo)}
.im-nota{display:block;font-size:11px;line-height:1.45;color:var(--text-dim);margin-top:3px}
.im-mais{grid-column:1/-1;margin-top:2px}
.im-mais summary{cursor:pointer;font-size:12px;color:var(--text-muted)}
.im-mais .im-campos{margin-top:9px}
.im-visor{max-width:440px}
.im-topo{display:grid;gap:14px 18px;align-items:start;
 grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr))}
.im-topo .im-campos{grid-template-columns:1fr}
.im-auto{margin:16px 0 0;padding:14px 16px;border:1px solid var(--line-strong);
 border-radius:var(--r-lg);background:var(--panel-2);scroll-margin-top:72px}
.im-auto:focus{outline:none}
#im_fusao{scroll-margin-top:72px}
.im-auto h4{margin:0 0 6px;font:650 14px/1.3 var(--font-display);color:var(--text)}
.im-auto p{margin:0 0 12px;font-size:12.5px;line-height:1.5;color:var(--text-muted)}
.im-auto [hidden],#im_mao[hidden],#im_mao [hidden]{display:none}
.im-auto .im-campo select{background:var(--panel)}
.im-tc-linha{display:flex;gap:8px;flex-wrap:wrap}
.im-tc-linha select{flex:1 1 200px;min-width:0;width:auto}
.im-tc-linha .ui-bt{white-space:nowrap}
.im-auto-bts{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 0}
.im-auto-bts .ui-bt{padding:9px 14px}
.im-auto .bg-msg:empty{min-height:0;margin:0}
.im-anda{display:flex;align-items:center;gap:10px 14px;flex-wrap:wrap}
.im-anda span{flex:1 1 200px;font-size:12.5px;color:var(--text)}
.im-barra{height:6px;margin:4px 0 12px;border-radius:99px;overflow:hidden;background:var(--line)}
.im-barra i{display:block;height:100%;width:0;border-radius:99px;background:var(--accent);
 transition:width .3s ease-out}
.im-tab{width:100%;border-collapse:collapse;margin:10px 0 0;font-size:12.5px;color:var(--text)}
.im-tab th,.im-tab td{padding:6px 8px;text-align:start;border-bottom:1px solid var(--line);
 vertical-align:top}
.im-tab th{font-size:11.5px;font-weight:500;color:var(--text-dim)}
.im-tab td{font-variant-numeric:tabular-nums}
.im-tab td.achado{font-weight:650}
.im-tab small{font-size:11px;font-weight:400;color:var(--text-dim);white-space:nowrap}
.im-fusao-q{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:14px 0 0}
.im-fusao-q figure{margin:0;min-width:0}
.im-fusao-q canvas{display:block;width:100%;aspect-ratio:1/1;background:var(--img-fundo);
 border-radius:var(--r-md)}
.im-fusao-q .im-mpr-q{display:block;min-height:0}
.im-fusao-q .espera canvas{opacity:.55}
.im-fusao-q figcaption{font:600 10.5px/1.3 var(--font-mono);letter-spacing:.06em;
 text-transform:uppercase;color:var(--text-dim);margin-top:6px}
.im-auto input[type=range]{width:100%;margin:6px 0 0;accent-color:var(--accent);cursor:pointer}
.im-auto input[type=range]:focus-visible,.im-auto select:focus-visible{
 outline:2px solid var(--accent);outline-offset:2px}
.im-mistura{display:flex;align-items:center;gap:10px;margin:10px 0 0;font-size:12px;
 color:var(--text-muted)}
.im-mistura input[type=range]{flex:1 1 120px;min-width:0;margin:0}
@media (max-width:620px){.im-fusao-q{grid-template-columns:repeat(2,minmax(0,1fr))}
 .im-fusao-q figure:first-child{grid-column:1/-1}.im-auto{padding:12px}
 .im-tab th,.im-tab td{padding:6px 4px}}
@media (prefers-reduced-motion:reduce){.im-barra i{transition:none}}
.im-mpr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0 0}
.im-mpr figure{margin:0}
.im-mpr-q{position:relative;background:var(--img-fundo);border-radius:var(--r-md);min-height:140px;
 display:flex;align-items:center;justify-content:center;overflow:hidden}
.im-mpr-q img{max-width:100%;max-height:300px;display:block;image-rendering:auto}
.im-mpr-q.com-bordas{padding:17px 19px}
.im-mpr-borda{position:absolute;z-index:1;pointer-events:none;white-space:nowrap;
 font-size:9.5px;font-weight:600;line-height:1;letter-spacing:.07em;text-transform:uppercase;
 color:var(--img-texto-fraco)}
.im-mpr-borda.cima{top:4px;left:50%;transform:translateX(-50%)}
.im-mpr-borda.baixo{bottom:4px;left:50%;transform:translateX(-50%)}
.im-mpr-borda.esquerda,.im-mpr-borda.direita{top:50%;writing-mode:vertical-rl}
.im-mpr-borda.esquerda{left:4px;transform:translateY(-50%) rotate(180deg)}
.im-mpr-borda.direita{right:4px;transform:translateY(-50%)}
.im-mpr figcaption{font:600 10.5px/1.3 var(--font-mono);letter-spacing:.06em;
 text-transform:uppercase;color:var(--text-dim);margin-top:5px}
.im-conf{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:12px 0 0}
.im-conf .ui-bt[aria-pressed="true"]{border-color:var(--success);color:var(--success)}
.im-conf>.im-nota{flex-basis:100%;margin-top:0}
.im-conf #im_inverter[aria-pressed="true"]{border-color:var(--accent);color:var(--accent)}
.im-conf #im_conf_estado[data-estado="conferida"]{color:var(--success)}
.im-conf #im_conf_estado[data-estado="falhou"]{color:var(--perigo)}
.im-medir{display:flex;align-items:center;gap:8px 10px;flex-wrap:wrap;margin:8px 0 0}
.im-medir .ui-bt[aria-pressed="true"]{border-color:var(--accent);color:var(--accent)}
.im-medir>.im-nota{flex:1 1 220px;margin-top:0}
.im-medir-mm{display:flex;align-items:center;gap:8px;flex-wrap:wrap;flex-basis:100%}
.im-medir-mm[hidden]{display:none}
.im-medir-mm label{font-size:11.5px;color:var(--text-dim)}
.im-medir-mm input{width:96px;box-sizing:border-box;padding:7px 9px;border-radius:var(--r-md);
 border:1px solid var(--line-strong);background:var(--panel-2);color:var(--text);font-size:12.5px}
.im-medir-mm input:focus{outline:none;border-color:var(--accent)}
.im-medir-camada{position:absolute;inset:0;width:100%;height:100%;z-index:2;
 cursor:crosshair;touch-action:none}
.im-medir-camada line{stroke-linecap:round}
.im-medir-camada .fundo{stroke:var(--img-fundo);stroke-width:4}
.im-medir-camada .traco{stroke:var(--img-texto);stroke-width:2}
.im-medir-camada .traco.solto{stroke-dasharray:6 4}
.im-medir-camada circle{fill:var(--img-fundo);stroke:var(--img-texto);stroke-width:2}
#im_laudo{margin-top:14px}
.im-frame{margin:10px 0 0}
"""

JS = "var imCacheVisor=" + radai_cache_visor.cliente("imagem") + ";\n" + u"""
var IM = {estado: {}, atual: null, visor: null, mprTimer: null, medida: null, mpr: {}, mprVez: 0,
          tcs: [], varreTc: null, escalaTimer: null, fus: null, mistura: 0.5};
var IM_MOTIVOS = __MOTIVOS__;
var IM_TELA = __TEXTOS__;
var IM_INTERVALO = __INTERVALO__;
var IM_PLANOS = __PLANOS__;
var IM_BORDAS = __BORDAS__;
var IM_BORDAS_DA_FUSAO = __BORDAS_DA_FUSAO__;
var IM_MEDIR_COMO = __MEDIR_COMO__;
var IM_NOTA_MEDIDA = __NOTA_MEDIDA__;
var IM_NOTA_SUGERIDA = __NOTA_SUGERIDA__;
var IM_CAMPOS = ['im_desc', 'im_mod', 'im_ori', 'im_esp', 'im_esc', 'im_pos', 'im_entre', 'im_z0', 'im_como'];
var IM_COBRANCA = {esp: ['im_esp', 'informe a espessura do corte'],
                   esc: ['im_esc', 'informe a escala'],
                   escala: ['im_conf_escala', __COBRA_A_CONFIRMACAO__],
                   ori: ['im_ori', 'escolha a orientação'],
                   modo: ['im_auto', __COBRA_O_CAMINHO__]};
var IM_MPR_FALHOU = 'não consegui reconstruir o MPR';
var IM_MPR_DEMORA = 20000;

function imVal(id){ return String(((bgEl(id) || {}).value || '')).trim() }
function imNumDe(t){
 var v = parseFloat(String(t == null ? '' : t).trim().replace(',', '.'));
 return (isNaN(v) || v <= 0) ? 0 : v;
}
function imNum(id){ return imNumDe(imVal(id)) }
function imPor(t){ return String(t).replace('.', ',') }
function imNovoEstado(s){
 var g = s.sugestoes || {};
 return {im_desc: s.descricao || '', im_mod: g.modalidade || 'MR', im_ori: g.orientacao || '',
         im_esp: g.espessura_mm ? imPor(g.espessura_mm) : '',
         im_esc: g.espacamento_mm ? imPor(g.espacamento_mm) : '',
         im_pos: 'HFS', im_entre: '', im_z0: '0', im_como: 'sc',
         escala: false, conferida: '', naTc: false, oriManual: false, decidiveis: [],
         invertida: false, escalaDe: '', mao: false, det: null, antes: null, parou: '',
         tc: '', espMexida: !!g.espessura_lida};
}
function imEstado(s){
 if(!s || !s.bilhete) return null;
 return IM.estado[s.bilhete] || (IM.estado[s.bilhete] = imNovoEstado(s));
}
function imFecharVisor(){
 imCacheVisor.fechar();
 IM.atual = null;
 imPararLaudo();
 if(IM.controlador) IM.controlador.abort();
 IM.controlador = null;
 ['linha','coluna'].forEach(function(corte){
  var q=bgEl('im_mpr_'+corte), img=q && q.querySelector('img');
  if(img){ img.onload=img.onerror=null; img.removeAttribute('src'); img.remove() }
 });
 IM.mpr = {};
 imMedirFechar();
 if(IM.visor){ try{ IM.visor.fechar() }catch(e){} }
 IM.visor = null;
 if(IM.mprTimer){ clearTimeout(IM.mprTimer); IM.mprTimer = null }
 clearTimeout(IM.escalaTimer);
 imFusaoFechar();
 if(IM.varreTc) IM.varreTc.parar(true);
 IM.varreTc = null;
}
function imEsquecer(){ imEscalaLargar(); imFecharVisor(); IM.estado = {}; IM.atual = null; IM.tcs = [] }
function imAbrir(s){
 imFecharVisor();
 IM.atual = s;
 var e = imEstado(s); if(!e) return;
 imCacheVisor.abrir(); IM.controlador = new AbortController();
 IM_CAMPOS.forEach(function(id){ var el = bgEl(id); if(el) el.value = e[id] });
 var esp = bgEl('im_esp'); if(esp) esp.classList.toggle('vazio', !imNumDe(e.im_esp));
 bgMsg('im_aviso', '', '');
 imNotaOrientacao();
 imNotaEscala();
 imPintarConfirmacoes();
 imVisor(s);
 imMpr();
 imLaudo();
 bgMsg('im_auto_msg', e.parou, e.parou ? 'erro' : '');
 imPintarAuto();
 imEscalaVigiar();
}
function imGuardar(){
 var e = imEstado(IM.atual); if(!e) return null;
 var esp = bgEl('im_esp'); if(esp && String(esp.value) !== String(e.im_esp)) e.espMexida = true;
 // GUARDA: com a escala achada na TC, a espessura que ninguém digitou é a distância entre cortes e muda com ela.
 if(esp && !e.espMexida && e.det && e.det.achado && imNumDe(imVal('im_entre'))) esp.value = imVal('im_entre');
 IM_CAMPOS.forEach(function(id){ var el = bgEl(id); if(el) e[id] = String(el.value == null ? '' : el.value) });
 return e;
}
function imNotaEscala(){
 var s = IM.atual, g = (s && s.sugestoes) || {}, e = imEstado(s) || {}, v = imNumDe(e.im_esc);
 bgTexto(bgEl('im_esc_nota'), !v ? 'informe a escala' : e.escalaDe === 'medida' ? IM_NOTA_MEDIDA
   : e.escalaDe === 'tc' ? IM_TELA.nota_da_tc : v !== g.espacamento_mm ? ''
   : IM_NOTA_SUGERIDA.replace('%s', imPor(g.fov_mm)).replace('%s', s.matriz));
}
function imNotaOrientacao(){
 var n = bgEl('im_ori_nota'), e = imEstado(IM.atual); if(!n || !e) return;
 var v = imVal('im_ori');
 bgTexto(n, e.oriManual ? '' : (v ? 'tirada da descrição da série: confira'
   : 'a descrição não diz a orientação: escolha'));
}
function imDescricaoMudou(){
 var e = imEstado(IM.atual); if(!e) return;
 if(!e.oriManual){
  var o = imOrientacaoDe(imVal('im_desc'));
  if(o && o !== e.im_ori){ bgEl('im_ori').value = o; imEscalaSoltar(e, IM_TELA.refazer) }
 }
 imMudou(true);
 imNotaOrientacao();
}
function imOrientacaoDe(t){
 var p = String(t || '').toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g, ' ').split(' ');
 var achadas = {};
 p.forEach(function(x){
  if(['axial','ax','axi','tra','trans','transversal','transverse','transverso'].indexOf(x) >= 0) achadas.axial = 1;
  if(['coronal','cor','coro'].indexOf(x) >= 0) achadas.coronal = 1;
  if(['sagital','sagittal','sag'].indexOf(x) >= 0) achadas.sagital = 1;
 });
 var k = Object.keys(achadas);
 return k.length === 1 ? k[0] : '';
}
function imOrientacaoMudou(){
 var e = imEstado(IM.atual); if(e){ e.oriManual = true; imEscalaSoltar(e, IM_TELA.refazer) }
 imMudou(true);
 imNotaOrientacao();
}
function imModalidadeMudou(){ imMudou() }
function imEscalaMudou(de){
 var e = imEstado(IM.atual);
 if(e){ e.escala = false; e.escalaDe = (de === 'medida') ? 'medida' : '' }
 imMudou(true);
 imPintarConfirmacoes();
 imNotaEscala();
}
function imInverter(){
 var e = imEstado(IM.atual); if(!e) return;
 e.invertida = !e.invertida;
 e.escala = false;
 imPintarConfirmacoes();
 imMudou(true);
}
function imMedirImg(){ var cx = bgEl('im_visor'); return cx ? cx.querySelector('.ue-img') : null }
function imMedirNaImagem(ev, livre){
 var img = imMedirImg(); if(!img || !img.naturalWidth) return null;
 var r = img.getBoundingClientRect(), nw = img.naturalWidth, nh = img.naturalHeight;
 var s = Math.min(r.width / nw, r.height / nh); if(!(s > 0)) return null;
 var x = (ev.clientX - r.left - (r.width - nw * s) / 2) / s;
 var y = (ev.clientY - r.top - (r.height - nh * s) / 2) / s;
 if(!livre && (x < 0 || y < 0 || x > nw || y > nh)) return null;
 return {x: x, y: y};
}
function imMedirNaTela(p){
 var img = imMedirImg(), m = IM.medida; if(!img || !m || !p || !img.naturalWidth) return null;
 var r = img.getBoundingClientRect(), c = m.camada.getBoundingClientRect();
 var nw = img.naturalWidth, nh = img.naturalHeight, s = Math.min(r.width / nw, r.height / nh);
 return {x: r.left + (r.width - nw * s) / 2 + p.x * s - c.left,
         y: r.top + (r.height - nh * s) / 2 + p.y * s - c.top};
}
function imMedirDesenhar(){
 var m = IM.medida; if(!m) return;
 var k = m.camada.childNodes, a = imMedirNaTela(m.a), b = imMedirNaTela(m.b || m.cursor);
 [k[0], k[1]].forEach(function(l){
  l.style.display = (a && b) ? '' : 'none';
  if(a && b){ l.setAttribute('x1', a.x); l.setAttribute('y1', a.y); l.setAttribute('x2', b.x); l.setAttribute('y2', b.y) }
 });
 k[1].setAttribute('class', 'traco' + (m.b ? '' : ' solto'));
 [[k[2], a], [k[3], m.b ? b : null]].forEach(function(x){
  x[0].style.display = x[1] ? '' : 'none';
  if(x[1]){ x[0].setAttribute('cx', x[1].x); x[0].setAttribute('cy', x[1].y) }
 });
}
function imMedir(){
 if(IM.medida){ imMedirFechar(); return }
 var cx = bgEl('im_visor'), vis = cx && cx.querySelector('.ue-visor');
 if(!vis || !IM.atual) return;
 try{ if(IM.visor && IM.visor.ajustar) IM.visor.ajustar() }catch(e){}
 var ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
 svg.setAttribute('class', 'im-medir-camada');
 svg.setAttribute('id', 'im_medir_camada');
 svg.setAttribute('aria-hidden', 'true');
 ['fundo', 'traco', '', ''].forEach(function(cl, i){
  var el = document.createElementNS(ns, i < 2 ? 'line' : 'circle');
  if(cl) el.setAttribute('class', cl); else el.setAttribute('r', '4');
  el.style.display = 'none';
  svg.appendChild(el);
 });
 vis.appendChild(svg);
 IM.medida = {a: null, b: null, cursor: null, camada: svg, visor: cx, tecla: function(ev){
  if(ev.key === 'Escape'){ ev.preventDefault(); ev.stopPropagation(); imMedirFechar() }
 }, redesenhar: function(){ requestAnimationFrame(imMedirDesenhar) }};
 svg.addEventListener('click', imMedirClique);
 svg.addEventListener('pointermove', imMedirMover);
 document.addEventListener('keydown', IM.medida.tecla, true);
 cx.addEventListener('click', IM.medida.redesenhar);
 window.addEventListener('resize', IM.medida.redesenhar);
 var bt = bgEl('im_medir'); if(bt) bt.setAttribute('aria-pressed', 'true');
 bgTexto(bgEl('im_medir_msg'), IM_MEDIR_COMO);
}
function imMedirClique(ev){
 var m = IM.medida; if(!m) return;
 ev.preventDefault();
 var p = imMedirNaImagem(ev); if(!p) return;
 var linha = bgEl('im_medir_mm_linha');
 if(!m.a || m.b){
  m.a = p; m.b = null; m.cursor = null;
  if(linha) linha.hidden = true;
  imMedirDesenhar();
  return;
 }
 if(Math.hypot(p.x - m.a.x, p.y - m.a.y) < 2) return;
 m.b = p; m.cursor = null;
 imMedirDesenhar();
 if(linha) linha.hidden = false;
 var mm = bgEl('im_medir_mm'); if(mm){ mm.value = ''; try{ mm.focus() }catch(e){} }
}
function imMedirMover(ev){
 var m = IM.medida; if(!m || !m.a || m.b) return;
 m.cursor = imMedirNaImagem(ev, true);
 imMedirDesenhar();
}
function imMedirTecla(ev){
 if(ev.key === 'Enter'){ ev.preventDefault(); imMedirUsar() }
}
function imMedirUsar(){
 var m = IM.medida, s = IM.atual; if(!m || !m.a || !m.b || !s) return;
 var mm = imNum('im_medir_mm'), campo = bgEl('im_esc');
 var px = Math.hypot(m.b.x - m.a.x, m.b.y - m.a.y) * (s.passo_previa || 1);
 var esc = (mm && px > 0) ? Math.round(mm / px * 10000) / 10000 : 0;
 if(!esc || !campo){ bgTremer(bgEl('im_medir_mm')); return }
 campo.value = imPor(esc);
 imMedirFechar();
 imEscalaMudou('medida');
}
function imMedirFechar(){
 var m = IM.medida; IM.medida = null;
 if(m){
  try{
   document.removeEventListener('keydown', m.tecla, true);
   window.removeEventListener('resize', m.redesenhar);
   m.visor.removeEventListener('click', m.redesenhar);
  }catch(e){}
  if(m.camada && m.camada.parentNode) m.camada.parentNode.removeChild(m.camada);
  bgTexto(bgEl('im_medir_msg'), '');
 }
 var bt = bgEl('im_medir'); if(bt) bt.setAttribute('aria-pressed', 'false');
 var l = bgEl('im_medir_mm_linha'); if(l) l.hidden = true;
}
function imMudou(mpr){
 var e = imGuardar(); if(!e) return;
 var esp = bgEl('im_esp'); if(esp) esp.classList.toggle('vazio', !imNumDe(e.im_esp));
 bgMsg('im_aviso', '', '');
 imReverAceite(IM.atual);
 imPintarConfirmacoes();
 if(typeof dcImagemMudou === 'function') dcImagemMudou(IM.atual);
 if(mpr){
  if(IM.mprTimer) clearTimeout(IM.mprTimer);
  IM.mprTimer = setTimeout(function(){ imMpr(); imFusaoPedir() }, IM_INTERVALO);
 }
 imLaudo();
}
function imGeometriaDe(e){
 var esc = imNumDe(e.im_esc);
 return {espacamento_mm: [esc, esc], espessura_mm: imNumDe(e.im_esp),
         entre_cortes_mm: imNumDe(e.im_entre),
         primeiro_corte_mm: parseFloat(String(e.im_z0 || '').replace(',', '.')) || 0,
         orientacao: e.im_ori || '', posicao_paciente: e.im_pos || '',
         ordem_invertida: !!e.invertida,
         deteccao: (e.det || {}).j || '', vista_na_tc: e.escala && e.naTc};
}
function imGeometriaConferida(s, e){
 var g = imGeometriaDe(e);
 return JSON.stringify([s.bilhete, s.n, s.selo, g.espacamento_mm, g.espessura_mm,
                        g.entre_cortes_mm || g.espessura_mm, g.orientacao, g.ordem_invertida, g.deteccao]);
}
function imReverAceite(s){
 var e = imEstado(s);
 // GUARDA: o aceite só vale para a série, a geometria e a fusão (ou o MPR) que a pessoa viu; a conversão grava a atual.
 if(e && e.escala && e.conferida !== imGeometriaConferida(s, e)) e.escala = false;
}
function imAceitosDe(e){ return e.escala ? (e.decidiveis || []).slice() : [] }
function imPedido(s){
 var e = imEstado(s); if(!e) return null;
 return {geometria: imGeometriaDe(e), descricao: e.im_desc || '', modalidade: e.im_mod || 'MR',
         como: e.im_como || 'sc', aceitar: imAceitosDe(e), selo: s.selo || ''};
}
function imFalta(s){
 var e = imEstado(s); if(!e) return 'esp';
 imReverAceite(s);
 if(!e.mao && !e.escala) return 'modo';
 if(!imNumDe(e.im_esp)) return 'esp';
 if(!imNumDe(e.im_esc)) return 'esc';
 if(!e.im_ori) return 'ori';
 if(!e.escala) return 'escala';
 return '';
}
function imCobrar(falta){
 var c = IM_COBRANCA[falta], d = (imEstado(IM.atual) || {}).det; if(!c) return;
 if(falta === 'esp'){ var esp = bgEl('im_esp'); if(esp) esp.classList.add('vazio') }
 if(falta === 'modo' && d) c = d.r ? ['im_usar', imCobraEscala()] : ['im_cancelar', IM_TELA.ocupada];
 imPintarAuto();
 bgMsg(falta === 'modo' ? 'im_auto_msg' : 'im_aviso', falta === 'escala' ? imCobraEscala() : c[1], 'erro');
 bgTremer(bgEl(c[0]));
}
function imVisor(s){
 var cx = bgEl('im_visor'); if(!cx || !window.RadaiUmEixo) return;
 var b = s.bilhete;
 bgMsg('im_visor_msg', '', '');
 var url = function(k){ return '/api/imagem/previa?b=' + encodeURIComponent(b) + '&k=' + k };
 IM.visor = RadaiUmEixo(cx, {n: s.n, emVoo: 3, inicio: Math.floor(s.n / 2), url: url,
  aoParar: function(st){
   try{ bgBrilho(cx.querySelector('.ue-visor'), false) }catch(e){}
   imVisorFalhou(s, url, st);
  }});
 bgVigiarVisor(cx, IM.visor, function(){ imVisorFalhou(s, url, 0) });
}
function imVisorFalhou(s, url, st){
 if(IM.atual !== s) return;
 if(st === 404){ bgMsg('im_visor_msg', 'recarregue a pasta', 'erro'); return }
 fetch(url(Math.floor(s.n / 2)), {signal:IM.controlador && IM.controlador.signal}).then(function(r){
  if(IM.atual !== s || r.status === 200) return;
  var m = '';
  try{ m = decodeURIComponent(r.headers.get('X-RadAI-Motivo') || '') }catch(e){ m = '' }
  bgErro('im_visor_msg', 'não consegui abrir as imagens', m || ('HTTP ' + r.status));
 }).catch(function(e){ if(IM.atual === s) bgErro('im_visor_msg', 'não consegui abrir as imagens', e) });
}
function imBordas(q, plano, mapa){
 if(!q) return;
 Array.prototype.slice.call(q.querySelectorAll('.im-mpr-borda')).forEach(function(el){
  el.parentNode.removeChild(el) });
 var b = (plano && (mapa || IM_BORDAS)[plano]) || {}, lados = Object.keys(b);
 q.classList.toggle('com-bordas', lados.length > 0);
 lados.forEach(function(lado){
  var el = document.createElement('span');
  el.className = 'im-mpr-borda ' + lado;
  el.setAttribute('data-im-borda', lado);
  el.setAttribute('data-radai-frase', '');
  el.textContent = b[lado];
  q.appendChild(el);
 });
 if(lados.length) bgTrad();
}
function imMprUrl(s, e, corte){
 var g = imGeometriaDe(e), esc = g.espacamento_mm[0], entre = g.entre_cortes_mm || g.espessura_mm;
 return !esc || !entre || s.n < 2 ? '' : '/api/imagem/mpr?b=' + encodeURIComponent(s.bilhete) + '&corte=' + corte
   + '&er=' + esc + '&ec=' + esc + '&entre=' + entre + '&ori=' + encodeURIComponent(g.orientacao || 'axial')
   + '&inv=' + (g.ordem_invertida ? 1 : 0);
}
function imMprEstado(s){
 var e = imEstado(s); if(!e) return '';
 if(s.n < 2) return 'pronto';
 var v = ['linha', 'coluna'].map(function(corte){
  var m = IM.mpr[corte];
  return m && m.url && m.url === imMprUrl(s, e, corte) ? m.estado : '';
 });
 return v.indexOf('falhou') >= 0 ? 'falhou' : (v[0] && v[1] ? 'pronto' : '');
}
function imMprGuardar(corte, url, estado){
 IM.mpr[corte] = {url: url, estado: estado};
 imPintarConfirmacoes();
}
function imMpr(){
 var s = IM.atual, e = imEstado(s); if(!s || !e) return;
 var planos = IM_PLANOS[imGeometriaDe(e).orientacao] || IM_PLANOS.axial;
 ['linha', 'coluna'].forEach(function(corte){
  var q = bgEl('im_mpr_' + corte), rot = bgEl('im_mpr_' + corte + '_rot');
  if(!q) return;
  bgTexto(rot, planos[corte]);
  var url = imMprUrl(s, e, corte), antigo = q.querySelector('img');
  // GUARDA: pedir de novo o mesmo corte aborta o primeiro pedido, e o navegador devolve erro no segundo.
  if(url && antigo && antigo.getAttribute('data-mpr') === url) return;
  imBordas(q, null);
  imMprGuardar(corte, url, '');
  if(!url){
   bgBrilho(q, false);
   q.innerHTML = '<span class="pp-sub">' + bgF(s.n < 2 ? 'uma imagem só: sem MPR'
     : 'informe a escala e a espessura para ver o MPR') + '</span>';
   bgTrad();
   return;
  }
  var img = document.createElement('img'), vez = 0;
  img.alt = '';
  img.setAttribute('data-mpr', url);
  bgBrilho(q, true, 'reconstruindo');
  function falhou(){
   bgBrilho(q, false);
   if(!q.querySelector('button')) q.insertAdjacentHTML('beforeend', '<span class="pp-sub">' + bgF(IM_MPR_FALHOU)
    + '</span> <button type="button" class="ui-bt">Tentar de novo</button>');
   q.querySelector('button').onclick = function(){
    bgMsg('im_aviso', '', '');
    // GUARDA: o mesmo endereço se junta ao pedido que ficou sem resposta; a nova tentativa leva outro número.
    IM.mprVez++;
    if(q.querySelector('img')) imAbrir(s); else imMpr();
   };
   imMprGuardar(corte, url, 'falhou');
   bgTrad();
  }
  img.onload = function(){
   if(img.parentNode !== q || IM.atual !== s) return;
   if(q.querySelector('button')){ q.replaceChildren(img); bgMsg('im_aviso', '', '') }
   bgBrilho(q, false);
   imBordas(q, planos[corte]);
   imMprGuardar(corte, url, 'pronto');
  };
  img.onerror = function(){
   if(img.parentNode !== q || IM.atual !== s) return;
   if(vez < 2){
    vez++;
    setTimeout(function(){ if(img.parentNode === q && IM.atual === s) img.src = url + '&vez=' + vez }, 800 * vez);
    return;
   }
   q.innerHTML = '';
   falhou();
  };
  if(antigo){ antigo.onload=antigo.onerror=null; antigo.removeAttribute('src') }
  if(antigo && !q.querySelector('button')) q.replaceChild(img, antigo); else { q.innerHTML = ''; q.appendChild(img) }
  img.src = url + (IM.mprVez ? '&vez=r' + IM.mprVez : '');
  // GUARDA: pedido sem resposta não chama onerror; sem o limite, a pessoa fica sem conferir e sem tentar de novo.
  setTimeout(function(){ if(img.parentNode === q && IM.atual === s && IM.mpr[corte].estado !== 'pronto') falhou() }, IM_MPR_DEMORA);
 });
}
function imConfirmarEscala(){
 var s = IM.atual, e = imGuardar(); if(!e) return;
 var falta = imFalta(s);
 if(falta && (falta !== 'escala' || imVistaEstado(s) !== 'pronto')){ imCobrar(falta); return }
 imAceitar(s, e, !e.escala);
}
function imAceitar(s, e, sim){
 e.escala = sim; e.naTc = sim && imSobreTc(e);
 e.conferida = sim ? imGeometriaConferida(s, e) : '';
 bgMsg('im_aviso', '', '');
 imPintarAuto();
 if(!sim && typeof dcImagemMudou === 'function') dcImagemMudou(s);
 if(typeof dcImagemLaudo === 'function') dcImagemLaudo(s, null);
 imLaudo();
}
function imVistaEstado(s){
 var e = imEstado(s), F = IM.fus; if(!imSobreTc(e)) return imMprEstado(s);
 if(!F || F.j !== e.det.j) return '';
 if(F.planos.every(function(p){ return p.chave === imChave(e) })) return 'pronto';
 return F.planos.some(function(p){ return p.falhou }) ? 'falhou' : '';
}
function imCobraEscala(){
 var falhou = imVistaEstado(IM.atual) === 'falhou';
 if(imSobreTc(imEstado(IM.atual))) return falhou ? IM_TELA.fusao_falhou : IM_TELA.cobra_na_fusao;
 return falhou ? IM_MPR_FALHOU : IM_COBRANCA.escala[1];
}
function imPintarConfirmacoes(){
 var st = imEstado(IM.atual) || {};
 var e = bgEl('im_conf_escala'), iv = bgEl('im_inverter');
 if(e) e.setAttribute('aria-pressed', st.escala ? 'true' : 'false');
 if(iv) iv.setAttribute('aria-pressed', st.invertida ? 'true' : 'false');
 if(!IM.atual) return;
 if(st.det && st.det.r) imPintarAviso(st, st.det.r);
 var vista = imVistaEstado(IM.atual), u = bgEl('im_usar'), n = bgEl('im_conf_estado');
 if(u) u.disabled = vista !== 'pronto';
 if(!n) return;
 n.setAttribute('data-estado', st.escala ? 'conferida' : (vista === 'falhou' ? 'falhou' : 'falta'));
 bgTexto(n, st.escala ? 'confirmada' : imCobraEscala());
}
function imNumFixo(v, casas){ return imPor(String(Number(Number(v).toFixed(casas)))) }
function imChave(e){
 return [imNumDe(e.im_esc), imNumDe(e.im_entre) || imNumDe(e.im_esp), e.invertida ? 1 : 0].join('|');
}
function imSobreTc(e){ return !!(e && e.det && e.det.r && e.det.r.planos && !e.det.saiu) }
function imEscalaCancelarNoServidor(j){
 if(j) bgPost('/api/imagem/escala/cancelar', {j: j}, {keepalive: true}).catch(function(){});
}
function imEscalaLargar(){
 Object.keys(IM.estado).forEach(function(b){
  var e = IM.estado[b], d = e.det;
  if(d && d.j) imEscalaCancelarNoServidor(d.j);
  if(d && !d.r) e.det = null;
 });
}
window.addEventListener('pagehide', imEscalaLargar);
window.addEventListener('beforeunload', function(ev){
 if(Object.keys(IM.estado).some(function(b){ var d = IM.estado[b].det; return d && !d.r })){ ev.preventDefault(); ev.returnValue = '' }
});
document.addEventListener('visibilitychange', function(){ if(!document.hidden) imEscalaVigiar() });
function imPorValores(e, v){
 var aqui = e === imEstado(IM.atual);
 ['im_esc', 'im_entre', 'im_esp'].forEach(function(id){
  if(id === 'im_esp' && e.espMexida && imNumDe(e.im_esp)) return;
  e[id] = v[id]; var el = aqui && bgEl(id); if(el) el.value = v[id];
 });
 e.invertida = v.invertida; e.escalaDe = v.escalaDe; e.mao = v.mao; e.escala = false;
 if(!aqui) return;
 imNotaEscala(); imMudou(true); imPintarAuto();
}
function imEscalaSoltar(e, frase){
 if(!e || !e.det) return;
 imEscalaCancelarNoServidor(e.det.j);
 e.det = null;
 imPorValores(e, e.antes);
 if(e !== imEstado(IM.atual)) return;
 clearTimeout(IM.escalaTimer);
 bgMsg('im_auto_msg', frase || '', '');
}
function imTcs(){
 var daqui = (typeof DC !== 'undefined' && DC.series) || [], vistas = {};
 return daqui.concat(IM.tcs).filter(function(t){
  if(!t || !t.bilhete || t.captura || String(t.modalidade || '').toUpperCase() !== 'CT'
     || (t.cortes | 0) < __MINIMO_DA_TC__ || vistas[t.bilhete]) return false;
  return (vistas[t.bilhete] = true);
 });
}
function imPintarTcs(e){
 var el = bgEl('im_tc'), l = imTcs(); if(!el) return;
 if(!l.some(function(t){ return t.bilhete === e.tc }))
  e.tc = (l.slice().sort(function(a, b){ return b.cortes - a.cortes })[0] || {}).bilhete || '';
 el.innerHTML = l.length ? l.map(function(t){
   return '<option translate="no" value="' + bgEsc(t.bilhete) + '">' + bgEsc((t.descricao || 'CT') + ' · ' + t.cortes
     + (t.espessura_mm ? ' × ' + imPor(t.espessura_mm) + ' mm' : '')) + '</option>';
  }).join('') : '<option value="">' + bgEsc(IM_TELA.sem_tc_aqui) + '</option>';
 el.disabled = !l.length; el.value = e.tc;
 var bt = bgEl('im_detectar'); if(bt) bt.disabled = !l.length;
}
function imTcMudou(){ var e = imEstado(IM.atual); if(e) e.tc = imVal('im_tc') }
function imTcProcurar(bt){
 var s = IM.atual; if(!window.uiExplorador || !window.uiVarrer || !s) return;
 window.uiExplorador({origem: bt, titulo: 'Escolher a pasta',
  inicial: (typeof DC !== 'undefined' && DC.fonte) || '', aoUsar: function(c){
   if(!c || IM.atual !== s) return;
   bgMsg('im_auto_msg', IM_TELA.procurando, '');
   IM.varreTc = window.uiVarrer({uso: 'bridge', chave: 'imagem_tc', pasta: c, dono: 'im_auto',
    aoFim: function(linhas){
     IM.varreTc = null;
     if(IM.atual !== s) return;
     var e = imEstado(s), antes = imTcs().length;
     IM.tcs = IM.tcs.concat(linhas || []);
     var l = imTcs().slice(antes);
     bgMsg('im_auto_msg', l.length ? '' : IM_TELA.sem_tc_la, l.length ? '' : 'erro');
     if(l.length) e.tc = l.sort(function(a, b){ return b.cortes - a.cortes })[0].bilhete;
     imPintarTcs(e); bgTrad();
    },
    aoErro: function(m){ IM.varreTc = null; if(IM.atual === s) bgMsg('im_auto_msg', m, 'erro') }});
  }});
}
function imDetectar(){
 var s = IM.atual, e = imGuardar(); if(!e) return;
 if(!e.im_ori){ imCobrar('ori'); return }
 if(!e.tc){ bgMsg('im_auto_msg', IM_TELA.escolha_tc, 'erro'); bgTremer(bgEl('im_tc_outra')); return }
 e.antes = {im_esc: e.im_esc, im_entre: e.im_entre, im_esp: e.im_esp, invertida: e.invertida,
            escalaDe: e.escalaDe, mao: e.mao};
 var d = e.det = {j: '', pct: 0, fase: IM_TELA.lendo, r: null};
 e.mao = e.escala = false; e.parou = e.outra = '';
 bgMsg('im_auto_msg', '', '');
 imMudou(); imPintarAuto();
 imFocar('im_cancelar');
 bgPost('/api/imagem/escala/iniciar', {b: s.bilhete, tc: e.tc, modalidade: e.im_mod,
   orientacao: e.im_ori, descricao: e.im_desc, selo: s.selo || ''}).then(function(r){
  if(e.det !== d){ imEscalaCancelarNoServidor(r && r.j); return }
  if(r && r.ocupada){ imEscalaParou(s, e, r.erro, true); e.outra = r.ocupada; if(IM.atual === s) imPintarAuto(); return }
  if(!r || !r.j){ imEscalaParou(s, e, (r && r.erro) || IM_TELA.falhou); return }
  d.j = r.j;
  imEscalaVigiar();
 }).catch(function(){ if(e.det === d) imEscalaParou(s, e, IM_TELA.falhou) });
}
function imEscalaParou(s, e, frase, cancelou){
 imEscalaSoltar(e);
 if(!cancelou){ e.mao = true; e.parou = frase }
 if(IM.atual !== s) return;
 imPintarAuto();
 bgMsg('im_auto_msg', frase, cancelou ? '' : 'erro');
 imFocar('im_detectar');
}
function imEscalaVigiar(){
 clearTimeout(IM.escalaTimer);
 var s = IM.atual, e = imEstado(s), d = e && e.det;
 if(!d || !d.j || d.r || document.hidden) return;
 fetch('/api/imagem/escala/estado?j=' + encodeURIComponent(d.j)).then(function(r){ return r.json() }).then(function(x){
  if(e.det !== d || d.r || IM.atual !== s) return;
  d.erros = 0;
  if(x.sumiu || x.erro || x.cancelada || (x.fim && !x.resultado)){
   imEscalaParou(s, e, x.erro || (x.cancelada ? IM_TELA.cancelada : IM_TELA.falhou), x.cancelada);
   return;
  }
  if(!x.fim){
   d.pct = x.pct | 0; d.fase = x.espera ? IM_TELA.espera : (x.fase || d.fase);
   imPintarAndamento(d);
   clearTimeout(IM.escalaTimer); IM.escalaTimer = setTimeout(imEscalaVigiar, 700);
   return;
  }
  d.r = x.resultado;
  imEscalaChegou(s, e, d.r);
 }).catch(function(){
  if(e.det !== d || IM.atual !== s) return;
  d.erros = (d.erros | 0) + 1;
  if(d.erros < 5) IM.escalaTimer = setTimeout(imEscalaVigiar, 1500);
  else imEscalaParou(s, e, IM_TELA.falhou);
 });
}
function imEscalaChegou(s, e, r){
 var a = r.achado, entre = a && imNumFixo(a.espacamento_mm, 2);
 var v = a && {im_esc: imNumFixo(a.escala_mm, 4), im_entre: entre, im_esp: entre, escalaDe: 'tc',
   mao: !r.confiavel, invertida: a.invertida};
 if(a && !r.fraco){ e.det.achado = imChave(v); imPorValores(e, v) } else { e.mao = true; imPintarAuto() }
 imFocar('im_auto', true);
}
function imAcharSerie(b){
 return typeof DC === 'undefined' ? -1 : DC.series.findIndex(function(s){ return s && s.imagem && s.bilhete === b });
}
function imIrOutra(){
 var e = imEstado(IM.atual), i = e ? imAcharSerie(e.outra) : -1; if(i < 0) return;
 e.outra = '';
 dcAbrir(i);
 imFocar('im_cancelar');
}
function imEscalaCancelar(){
 var s = IM.atual, e = imEstado(s); if(e && e.det) imEscalaParou(s, e, IM_TELA.cancelada, true);
}
function imUsarValores(){
 var s = IM.atual, e = imGuardar(); if(!imSobreTc(e) || imVistaEstado(s) !== 'pronto') return;
 bgMsg('im_auto_msg', '', '');
 imAceitar(s, e, true);
 imFocar('im_auto', true);
}
function imAbrirMao(){
 var s = IM.atual, e = imEstado(s); if(!e) return;
 e.mao = true; e.parou = '';
 bgMsg('im_auto_msg', '', '');
 imAceitar(s, e, false);
 imFocar('im_esc', true);
 if(imSobreTc(e)) bgEl('im_fusao').scrollIntoView();
}
function imRefazer(){ imEscalaSoltar(imEstado(IM.atual)); imFocar('im_detectar') }
function imFocar(id, parado){ var el = bgEl(id); if(el) el.focus({preventScroll: !!parado}) }
function imMostrar(id, sim){ var el = bgEl(id); if(el) el.hidden = !sim }
function imPintarAndamento(d){
 var b = bgEl('im_barra'), i = bgEl('im_barra_i');
 if(b) b.setAttribute('aria-valuenow', d.pct);
 if(i && i.style) i.style.width = Math.max(3, d.pct) + '%';
 var f = bgEl('im_fase'); if(f && f.getAttribute('data-f') !== d.fase){ f.setAttribute('data-f', d.fase); bgTexto(f, d.fase) }
}
function imPintarAuto(){
 var e = imEstado(IM.atual); if(!e) return;
 var d = e.det, r = d && d.r, mao = e.mao, tc = imSobreTc(e);
 imMostrar('im_auto_ini', !d); imMostrar('im_anda', !!d && !r); imMostrar('im_res', !!r);
 imMostrar('im_fusao', tc); imMostrar('im_mao', mao);
 imMostrar('im_sem_tc', !mao);
 imMostrar('im_usar', tc && r.confiavel && !mao && !e.escala);
 imMostrar('im_abrir_mao', !!r && !mao);
 imMostrar('im_refazer', !!r);
 imMostrar('im_ir_outra', !d && !!e.outra && imAcharSerie(e.outra) >= 0);
 imMostrar('im_conf_nota', !tc); imMostrar('im_ver_mpr', !tc);
 if(!d) imPintarTcs(e);
 else if(!r) imPintarAndamento(d);
 else imPintarResultado(r);
 if(tc) imFusaoAbrir(e); else imFusaoFechar();
 bgTexto(bgEl('im_conf_escala_t'), tc ? IM_TELA.conferi_na_fusao : IM_TELA.conferi_no_mpr);
 imPintarConfirmacoes();
 bgTrad();
}
function imPintarAviso(e, r){
 var el = bgEl('im_res_aviso'), bom = r.confiavel, mudou = r.achado && imChave(e) !== e.det.achado, t;
 // GUARDA: o encaixe é dos valores achados; mexeu num deles, a tela não pode seguir dizendo que encaixa.
 if(e.escala) t = mudou ? [IM_TELA.em_uso, IM_TELA.os_seus] : [IM_TELA.em_uso];
 else if(bom && mudou) t = [IM_TELA.mudou, imCobraEscala()];
 else if(bom) t = [IM_TELA.encaixa, r.padrao.encaixa ? IM_TELA.padrao_serve : r.padrao.perto ? IM_TELA.padrao_perto : IM_TELA.padrao_nao_serve,
                   imSobreTc(e) ? IM_TELA.confira : imCobraEscala()];
 else t = [IM_TELA.nao_confirmado, IM_MOTIVOS[r.motivo] || IM_MOTIVOS.nota_baixa,
           !imSobreTc(e) ? IM_TELA.sem_palpite : r.fraco ? IM_TELA.sem_preencher : IM_TELA.palpite];
 if(!el || el.getAttribute('data-f') === t.join('|')) return;
 el.setAttribute('data-f', t.join('|'));
 el.className = 'dc-falta ' + (e.escala || (bom && !mudou) ? 'bom' : 'decide');
 bgHTML(el, t.map(function(x, i){ return '<div class="' + (i ? 'dd' : 'tt') + '">' + bgF(x) + '</div>' }).join(''));
}
function imPintarResultado(r){
 var a = r.fraco ? null : r.achado, p = r.padrao;
 // GUARDA: sem o sentido marcado, em árabe o número e a unidade trocam de lugar.
 var num = function(t){ return '<span translate="no" dir="ltr">' + t + '</span>' };
 var linha = function(rot, x, y, inc){
  return '<tr><th scope="row">' + bgF(rot) + '</th><td>' + x + '</td><td class="achado">' + y
   + (inc ? ' <small>' + num('±' + imNumFixo(inc, 1) + '%') + '</small>' : '') + '</td></tr>';
 };
 var inc = (a && a.incerteza) || {}, mm = function(v){ return num(imNumFixo(v, 2) + ' mm') };
 var campo = function(c){ return num(c[0] + ' × ' + c[1] + ' mm') };
 bgHTML(bgEl('im_res_tab'), !a ? '' : '<table class="im-tab"><thead><tr><td></td><th scope="col">' + bgF('ajuste padrão')
  + '</th><th scope="col">' + bgF('achado na TC') + '</th></tr></thead><tbody>'
  + linha('campo de visão', campo(p.campo_mm), campo(a.campo_mm), inc.escala_pct)
  + linha('escala (mm por pixel)', num(imNumFixo(p.escala_mm, 3)), num(imNumFixo(a.escala_mm, 3)))
  + linha('distância entre cortes', mm(p.espacamento_mm), mm(a.espacamento_mm), inc.espacamento_pct)
  + linha('ordem dos cortes', bgF('a dos arquivos'), bgF(a.invertida ? 'invertida' : 'a dos arquivos'))
  + '</tbody></table>' + (inc.escala_pct ? '<p class="im-nota">' + bgF(IM_TELA.margem) + '</p>' : ''));
}
function imFusaoFechar(){
 if(IM.fus) IM.fus.planos.forEach(function(p){ if(p.ctl) p.ctl.abort() });
 IM.fus = null;
}
function imFusaoAbrir(e){
 var q = bgEl('im_fusao_q'), j = e.det.j; if(!q || (IM.fus && IM.fus.j === j)) return;
 imFusaoFechar();
 var F = IM.fus = {j: j, planos: e.det.r.planos.map(function(p, i){
  return {eixo: i, n: p.n, k: Math.floor(p.n / 2), img: null, ctl: null, falta: false, falhou: false};
 })};
 q.innerHTML = e.det.r.planos.map(function(p, i){
  return '<figure><div class="im-mpr-q"><canvas id="im_fus_c' + i + '" role="img" aria-label="' + bgEsc(p.nome) + '"></canvas></div>'
   + '<figcaption data-radai-frase>' + bgEsc(p.nome) + '</figcaption>'
   + '<input type="range" id="im_fus_k' + i + '" min="0" max="' + (p.n - 1) + '" value="' + F.planos[i].k
   + '" aria-label="corte ' + bgEsc(p.nome) + '"></figure>';
 }).join('');
 F.planos.forEach(function(p, i){
  imBordas(bgEl('im_fus_c' + i).parentNode, e.det.r.planos[i].nome, IM_BORDAS_DA_FUSAO);
  bgEl('im_fus_k' + i).addEventListener('input', function(){ p.k = this.value | 0; imFusaoPlano(p) });
 });
 var m = bgEl('im_mistura'); if(m) m.value = Math.round(IM.mistura * 100);
 imFusaoAvisar(F);
 bgTrad();
 imFusaoPedir();
}
function imFusaoAvisar(F){
 var falhou = F.planos.some(function(p){ return p.falhou });
 bgMsg('im_fusao_msg', falhou ? IM_TELA.fusao_falhou : '', falhou ? 'erro' : '');
 imMostrar('im_fusao_bt', falhou);
 imPintarConfirmacoes();
}
function imFusaoSaiu(e){
 if(e.mao || e.escala){ e.det.saiu = true; imPintarAuto() } else imEscalaSoltar(e);
 bgMsg('im_auto_msg', IM_TELA.fusao_saiu, e.escala ? '' : 'erro');
}
function imFusaoPedir(){ if(IM.fus) IM.fus.planos.forEach(imFusaoPlano) }
function imFusaoPlano(p){
 var F = IM.fus, e = imEstado(IM.atual); if(!F || !e) return;
 var chave = imChave(e), v = chave.split('|'), k = p.k; if(!+v[0] || !+v[1]) return;
 if(p.ctl){ p.falta = true; return }
 p.falta = false;
 if(p.chave === chave && p.visto === k){ p.falhou = false; imFusaoAvisar(F); return }
 var c = bgEl('im_fus_c' + p.eixo), ctl = p.ctl = new AbortController(), tarde = false;
 // GUARDA: pedido sem resposta prenderia o plano; passado o limite ele conta como falha e a pessoa tenta de novo.
 var limite = setTimeout(function(){ tarde = true; ctl.abort() }, IM_MPR_DEMORA);
 if(p.chave !== chave) c.parentNode.classList.add('espera');
 fetch('/api/imagem/escala/fusao?j=' + encodeURIComponent(F.j) + '&eixo=' + p.eixo + '&k=' + k
   + '&esc=' + v[0] + '&entre=' + v[1] + '&inv=' + v[2], {signal: ctl.signal}).then(function(r){
  if(!r.ok) throw new Error(String(r.status));
  return r.blob();
 }).then(function(b){ return createImageBitmap(b) }).then(function(img){
  if(IM.fus !== F) return;
  p.img = img; p.chave = chave; p.visto = k; p.falhou = false;
  c.parentNode.classList.remove('espera');
  imFusaoPintar(p);
  imFusaoAvisar(F);
 }).catch(function(x){
  if(IM.fus !== F || (ctl.signal.aborted && !tarde)) return;
  if(String(x.message) === '404'){ imFusaoSaiu(e); return }
  p.falhou = true;
  imFusaoAvisar(F);
 }).finally(function(){
  clearTimeout(limite);
  p.ctl = null;
  if(p.falta && IM.fus === F) imFusaoPlano(p);
 });
}
function imFusaoPintar(p){
 var c = bgEl('im_fus_c' + p.eixo), i = p.img; if(!c || !i) return;
 var w = i.width, h = i.height / 2, g;
 if(c.width !== w || c.height !== h){ c.width = w; c.height = h }
 g = c.getContext('2d');
 g.globalAlpha = 1; g.drawImage(i, 0, 0, w, h, 0, 0, w, h);
 g.globalAlpha = IM.mistura; g.drawImage(i, 0, h, w, h, 0, 0, w, h);
}
function imMisturaMudou(v){
 IM.mistura = Math.max(0, Math.min(1, v / 100));
 if(IM.fus) IM.fus.planos.forEach(imFusaoPintar);
}
function imLerLaudo(s, signal){
 var e = imEstado(s); if(!e) return Promise.resolve(null);
 return bgPost('/api/imagem/laudo', {b: s.bilhete, geometria: imGeometriaDe(e), aceitar: imAceitosDe(e)}, {signal:signal})
  .then(function(d){
   if(signal && signal.aborted) return null;
   if(d && !d.erro) e.decidiveis = d.decidiveis || [];
   return d;
  });
}
function imPararLaudo(){
 if(IM.laudoTimer) clearTimeout(IM.laudoTimer);
 if(IM.laudoCtl) IM.laudoCtl.abort();
 IM.laudoCtl = null;
 IM.laudoTimer = null;
}
function imLaudo(){
 imPararLaudo();
 var s = IM.atual; if(!s || document.hidden) return;
 IM.laudoTimer = setTimeout(function(){
  IM.laudoTimer = null;
  var ctl = new AbortController();
  IM.laudoCtl = ctl;
  imLerLaudo(s, ctl.signal).then(function(d){
   if(!d || ctl.signal.aborted || IM.atual !== s) return;
   if(typeof dcImagemLaudo === 'function') dcImagemLaudo(s, d);
   if(d.erro){ bgHTML(bgEl('im_laudo'), '<p class="bg-nao">' + bgEsc(d.erro) + '</p>'); return }
   imPintarConfirmacoes();
   imPintarLaudo(d);
  }).catch(function(){}).finally(function(){ if(IM.laudoCtl === ctl) IM.laudoCtl = null });
 }, IM_INTERVALO);
}
function imPintarLaudo(d){
 var st = imEstado(IM.atual) || {};
 var h = '', todos = d.achados || [], dec = d.decidiveis || [];
 todos.forEach(function(a){
  if(a.ok) return;
  if(a.alerta){
   h += '<div class="dc-falta decide"><span class="marca">' + bgF('alerta') + '</span>'
     + '<span class="tt">' + bgEsc(a.titulo) + '</span>'
     + (a.detalhe ? '<div class="dd">' + bgEsc(a.detalhe) + '</div>' : '') + '</div>';
  } else if(a.resolve === false && dec.indexOf(a.titulo) >= 0){
   h += '<div class="dc-falta ' + (st.escala ? 'bom' : 'decide') + '"><span class="marca">'
     + bgF(st.escala ? 'confirmada' : 'confirme') + '</span>'
     + '<span class="tt">' + bgEsc(a.titulo) + '</span>'
     + (a.detalhe ? '<div class="dd">' + bgEsc(a.detalhe) + '</div>' : '')
     + (a.o_que_faz ? '<div class="faz">' + bgEsc(a.o_que_faz) + '</div>' : '') + '</div>';
  } else if(a.resolve === false){
   h += '<div class="dc-falta ruim"><span class="marca">'
     + bgF(a.impede ? 'não converte' : 'falta informar') + '</span>'
     + '<span class="tt">' + bgEsc(a.titulo) + '</span>'
     + (a.detalhe ? '<div class="dd">' + bgEsc(a.detalhe) + '</div>' : '')
     + (a.o_que_faz ? '<div class="faz">' + bgEsc(a.o_que_faz) + '</div>' : '') + '</div>';
  }
 });
 bgHTML(bgEl('im_laudo'), h);
}
"""

JS = (JS.replace(u"__INTERVALO__", str(int(INTERVALO_DO_MPR_MS)))
      .replace(u"__PLANOS__", json.dumps(radai_image.PLANOS_DO_MPR,
                                         ensure_ascii=False))
      .replace(u"__BORDAS_DA_FUSAO__", json.dumps(BORDAS_DA_FUSAO, ensure_ascii=False))
      .replace(u"__BORDAS__", json.dumps(radai_image.BORDAS_DO_MPR,
                                         ensure_ascii=False)))


def _opcoes(valores, rotulos=None):
    return u"".join(u'<option value="%s">%s</option>'
                    % (_esc(v), _esc((rotulos or {}).get(v, v))) for v in valores)


def _campo(ident, rotulo, controle, nota=u"", largo=False, obrigatorio=False):
    return (u'<div class="im-campo%s"><label for="%s"><span data-radai-frase>%s'
            u'</span>%s</label>%s%s</div>'
            % (u" largo" if largo else u"", ident, rotulo,
               u" <b>*</b>" if obrigatorio else u"", controle,
               (u'<span class="im-nota" id="%s_nota">%s</span>' % (ident, nota))
               if nota is not None else u""))


NOTA_DO_FRAME = (u"A série que nasce de JPEG ou PNG tem Frame of Reference "
                 u"próprio e não carrega Hounsfield")

COMO_DESACHATAR = (
    u"Com a espessura certa, achatado quer dizer escala maior que a real: a "
    u"sugerida supõe o campo típico da modalidade, e a imagem exportada com "
    u"zoom tem menos milímetro por pixel. Meça uma distância conhecida no "
    u"axial, como a régua gravada na imagem, e a escala sai da conta; sem "
    u"medida, diminua a escala até o redondo sair redondo (esticado, "
    u"aumente). Com intervalo entre os cortes, informe a distância entre eles.")

NOTA_DO_ENTRE = (u"de centro a centro de dois cortes vizinhos; vazia, igual à "
                 u"espessura")

NOTA_DA_ORDEM = (
    u"Se o MPR mostrar a cabeça embaixo (ou a frente atrás), a ordem dos "
    u"cortes está invertida: inverta aqui, porque o registro rígido não "
    u"desfaz um espelho.")

BOTAO_MEDIR = u"Medir uma distância conhecida"
MEDIR_COMO = (u"Clique no começo e no fim de um traço de comprimento conhecido, "
              u"como a régua gravada na imagem. Esc cancela.")
ROTULO_DO_TRACO = u"comprimento do traço (mm)"
BOTAO_USAR_NA_ESCALA = u"Usar na escala"
NOTA_MEDIDA = u"medida na imagem: confira no MPR"
BOTAO_INVERTER = u"Inverter a ordem dos cortes"
BOTAO_CONFIRMAR = u"Conferi no MPR a escala e a ordem dos cortes"
NOTA_DA_CONFIRMACAO = (
    u"Confirme depois de ver, no MPR, o redondo redondo e a cabeça para cima "
    u"no coronal e no sagital: o registro rígido não corrige tamanho nem "
    u"desfaz espelho.")
COBRA_A_CONFIRMACAO = u"confira no MPR a escala e a ordem dos cortes e confirme"
NOTA_DA_SUGERIDA = u"sugerida para um campo de %s mm em %s pixels: confira no MPR"

TITULO_DA_ESCALA = u"Escala e distância entre cortes"
EXPLICA_A_DETECCAO = (
    u"Com a TC de simulação do mesmo paciente, a tela testa primeiro o ajuste padrão. "
    u"Se ele não encaixar, procura a escala e a distância que encaixam. Depois, você "
    u"confere a fusão e valida, ou ajusta à mão. Sem a TC, o ajuste é às cegas.")
NOTA_DA_TC = u"A TC é lida onde está e não sai da estação."
BOTAO_DETECTAR = u"Detectar pela TC de simulação"
BOTAO_SEM_TC = u"Seguir sem TC"
BOTAO_USAR = u"Usar estes valores"
BOTAO_A_MAO = u"Ajustar à mão"
BOTAO_DE_NOVO = u"Detectar de novo"
BOTAO_IR_ATE_ELA = u"Ir até a detecção em andamento"
NOTA_DO_TEMPO = (u"Leva de 5 a 20 minutos. Se você sair desta página, a detecção é "
                 u"cancelada; trocar de série não cancela.")
COBRA_O_CAMINHO = u"detecte pela TC de simulação ou siga sem ela"
MOTIVOS = {
    "tronco": u"No tronco, o corpo muda de forma entre um exame e outro: só o crânio "
              u"permite confirmar.",
    "discordam": u"Os dois métodos deram valores diferentes.",
    "lado": u"Não deu para provar o lado: confira se a direita e a esquerda não estão "
            u"trocadas.",
    "pouca_anatomia": u"Há pouca anatomia em comum entre a imagem e a TC.",
    "poucos_cortes": u"São poucos cortes para estimar a distância entre eles.",
    "nota_baixa": u"O encaixe com a TC ficou fraco: confira se ela é deste paciente e se os "
                  u"lados não estão trocados.",
    "margem": u"A margem de erro ficou grande demais para confirmar.",
    "espelhada": u"A imagem encaixa melhor espelhada: ela pode ter sido salva com os "
                 u"lados trocados. Confira o lado antes de usar.",
    "sem_rede": u"O modelo de anatomia não está instalado, e um método sozinho não "
                u"basta para confirmar.",
}
TEXTOS = {
    "sem_tc_aqui": u"nenhuma TC nesta pasta",
    "sem_tc_la": u"Não achei TC nessa pasta.",
    "procurando": u"procurando a TC…",
    "escolha_tc": ESCOLHA_A_TC,
    "lendo": FASE_DE_LEITURA,
    "espera": u"esperando a vez na fila da estação",
    "falhou": DETECCAO_FALHOU,
    "cancelada": u"Detecção cancelada.",
    "refazer": u"A orientação mudou: detecte de novo.",
    "encaixa": u"A imagem encaixa na TC com estes valores",
    "nao_confirmado": u"Não deu para confirmar o encaixe",
    "em_uso": u"Valores em uso, conferidos por você",
    "mudou": u"Valores ajustados por você",
    "os_seus": u"São os valores dos campos abaixo, não os achados na TC.",
    "padrao_serve": u"O ajuste padrão já encaixava.",
    "padrao_nao_serve": u"O ajuste padrão não encaixava.",
    "padrao_perto": u"O ajuste padrão chegou perto, mas estes valores encaixam melhor.",
    "margem": u"± é a margem de erro: o valor certo pode estar em qualquer ponto dessa faixa.",
    "sem_preencher": u"Nada foi preenchido: ajuste os campos à mão, olhando a fusão.",
    "outra": DETECCAO_EM_OUTRA,
    "confira": u"É uma estimativa: confira na fusão antes de usar.",
    "palpite": u"O melhor palpite já está nos campos abaixo, como ponto de partida. "
               u"Ajuste olhando a fusão e confirme.",
    "sem_palpite": u"Siga à mão, conferindo no MPR.",
    "nota_da_tc": u"estimada pela TC de simulação: confira na fusão",
    "conferi_na_fusao": u"Conferi na fusão a escala e a ordem dos cortes",
    "cobra_na_fusao": u"confira na fusão a escala e a ordem dos cortes e confirme",
    "ocupada": DETECCAO_OCUPADA,
    "conferi_no_mpr": BOTAO_CONFIRMAR,
    "fusao_saiu": u"A fusão saiu da memória: detecte de novo para vê-la.",
    "fusao_falhou": u"Não consegui montar a fusão.",
}

JS = (JS.replace(u"__MOTIVOS__", json.dumps(MOTIVOS, ensure_ascii=False))
      .replace(u"__TEXTOS__", json.dumps(TEXTOS, ensure_ascii=False))
      .replace(u"__COBRA_O_CAMINHO__", json.dumps(COBRA_O_CAMINHO, ensure_ascii=False))
      .replace(u"__MINIMO_DA_TC__", str(MINIMO_DE_CORTES_DA_TC)))
JS = (JS.replace(u"__MEDIR_COMO__", json.dumps(MEDIR_COMO, ensure_ascii=False))
      .replace(u"__NOTA_MEDIDA__", json.dumps(NOTA_MEDIDA, ensure_ascii=False))
      .replace(u"__NOTA_SUGERIDA__", json.dumps(NOTA_DA_SUGERIDA,
                                                ensure_ascii=False))
      .replace(u"__COBRA_A_CONFIRMACAO__", json.dumps(COBRA_A_CONFIRMACAO,
                                                      ensure_ascii=False)))

AJUDA_NO_PIPELINE = (
    u"Um JPEG não guarda milímetro por pixel, espessura nem orientação. A "
    u"escala e a espessura vêm sugeridas, e a orientação sai da descrição da "
    u"série («RM t2 axial» é axial): confira. A espessura é obrigatória; com "
    u"intervalo entre os cortes, informe ao lado a distância entre eles. A "
    u"escala sai melhor medida: «Medir uma distância conhecida» pede dois "
    u"cliques no axial sobre um traço de comprimento conhecido, como a régua "
    u"gravada na imagem, e os milímetros dele. O padrão supõe o primeiro "
    u"arquivo nos pés (na série coronal, na frente; na sagital, à esquerda do "
    u"paciente), e as pontas do MPR dizem para onde fica o paciente: se a "
    u"cabeça aparecer junto de «caudal», ou a frente ou os lados estiverem "
    u"trocados, use «Inverter a ordem dos cortes». Antes de converter, "
    u"confirme num clique que conferiu no MPR a escala e a ordem: escala "
    u"errada põe na fusão uma imagem do tamanho errado, ordem trocada põe um "
    u"espelho, e o registro rígido não corrige nenhum dos dois.",
    u"A imagem não diz de quem é: a série sai como paciente DESCONHECIDO, com "
    u"um ID gerado (EXTERNO com a data, a hora e um sufixo aleatório curto), "
    u"e a pasta de entrega leva um LEIA-ME.txt. Atribua ao paciente certo no "
    u"TPS: ele pode criar paciente novo ou associar à pessoa errada.",
    u"Texto do visualizador gravado na imagem não é recortado: recortar "
    u"mudaria a geometria da fusão. Fica um alerta. Com uma imagem só não dá "
    u"para conferir, e o alerta diz isso.",
    u"Se a TC de simulação do paciente estiver na estação, comece por «Detectar pela TC de "
    u"simulação»: a escala e a distância entre cortes saem da fusão com ela, e você confere "
    u"antes de usar. Sem a TC, siga à mão.")


def _deteccao():
    bt = (u'<button type="button" class="ui-bt%s" id="%s" onclick="%s">'
          u'<span data-radai-frase>%s</span></button>')
    return (
        u'<section class="im-auto" id="im_auto" tabindex="-1" aria-labelledby="im_auto_t">'
        u'<h4 id="im_auto_t" data-radai-frase>%s</h4>'
        u'<div id="im_auto_ini"><p data-radai-frase>%s</p>'
        u'<div class="im-campo"><label for="im_tc"><span data-radai-frase>TC de simulação'
        u'</span></label><div class="im-tc-linha">'
        u'<select id="im_tc" onchange="imTcMudou()"></select>%s</div>'
        u'<span class="im-nota" data-radai-frase>%s</span></div>'
        u'<div class="im-auto-bts">%s%s</div></div>'
        u'<div id="im_anda" hidden><div class="im-barra" id="im_barra" role="progressbar" '
        u'aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" aria-labelledby="im_fase">'
        u'<i id="im_barra_i"></i></div><div class="im-anda"><span id="im_fase" role="status" '
        u'aria-live="polite"></span>%s</div><p class="im-nota" data-radai-frase>%s</p></div>'
        u'<div id="im_res" hidden><div class="dc-falta" id="im_res_aviso" role="status"></div>'
        u'<div id="im_res_tab"></div></div>'
        u'<div id="im_fusao" hidden><div class="im-fusao-q" id="im_fusao_q"></div>'
        u'<label class="im-mistura"><span data-radai-frase>só a TC</span>'
        u'<input type="range" id="im_mistura" min="0" max="100" value="50" '
        u'aria-label="transparência da imagem sobre a TC" '
        u'oninput="imMisturaMudou(+this.value)"><span data-radai-frase>só a imagem</span></label>'
        u'<div id="im_fusao_msg" class="bg-msg" role="status" aria-live="polite"></div>%s</div>'
        u'<div class="im-auto-bts" id="im_res_bts">%s%s%s%s</div>'
        u'<div id="im_auto_msg" class="bg-msg" role="status" aria-live="polite"></div>'
        u'</section>'
        % (TITULO_DA_ESCALA, EXPLICA_A_DETECCAO,
           bt % (u"", u"im_tc_outra", u"imTcProcurar(this)", u"Procurar outra pasta"),
           NOTA_DA_TC,
           bt % (u" pri", u"im_detectar", u"imDetectar()", BOTAO_DETECTAR),
           bt % (u"", u"im_sem_tc", u"imAbrirMao()", BOTAO_SEM_TC),
           bt % (u"", u"im_cancelar", u"imEscalaCancelar()", u"Cancelar"), NOTA_DO_TEMPO,
           (bt % (u"", u"im_fusao_bt", u"imFusaoPedir()", u"Tentar de novo"))
           .replace(u"<button ", u"<button hidden ", 1),
           (bt % (u" pri", u"im_usar", u"imUsarValores()", BOTAO_USAR))
           .replace(u"<button ", u"<button hidden disabled ", 1),
           (bt % (u"", u"im_abrir_mao", u"imAbrirMao()", BOTAO_A_MAO))
           .replace(u"<button ", u"<button hidden ", 1),
           (bt % (u"", u"im_refazer", u"imRefazer()", BOTAO_DE_NOVO))
           .replace(u"<button ", u"<button hidden ", 1),
           (bt % (u"", u"im_ir_outra", u"imIrOutra()", BOTAO_IR_ATE_ELA))
           .replace(u"<button ", u"<button hidden ", 1)))


def ajuste():
    texto = (u'<input type="text" id="%s" %s>')
    topo = (
        _campo(u"im_desc", u"descrição da série",
               texto % (u"im_desc", u'spellcheck="false" '
                        u'oninput="imDescricaoMudou()"'), nota=None, largo=True)
        + _campo(u"im_mod", u"modalidade",
                 u'<select id="im_mod" onchange="imModalidadeMudou()">%s</select>'
                 % _opcoes((u"MR", u"CT")), nota=None)
        + _campo(u"im_ori", u"orientação",
                 u'<select id="im_ori" onchange="imOrientacaoMudou()">'
                 u'<option value=""></option>%s</select>'
                 % _opcoes(sorted(radai_image.ORIENTACOES)), nota=u""))
    campos = (
        _campo(u"im_esp", u"espessura do corte (mm)",
                 texto % (u"im_esp", u'inputmode="decimal" required '
                          u'aria-required="true" oninput="imMudou(true)"'),
                 nota=None, obrigatorio=True)
        + _campo(u"im_entre", u"distância entre cortes (mm)",
                 texto % (u"im_entre", u'inputmode="decimal" '
                          u'placeholder="igual à espessura" '
                          u'oninput="imMudou(true)"'),
                 nota=_esc(NOTA_DO_ENTRE))
        + _campo(u"im_esc", u"escala (mm por pixel)",
                 texto % (u"im_esc", u'inputmode="decimal" '
                          u'oninput="imEscalaMudou()"'), nota=u"")
        + _campo(u"im_pos", u"posição do paciente",
                 u'<select id="im_pos" onchange="imMudou()">%s</select>'
                 % _opcoes(POSICOES), nota=None)
        + u'<details class="im-mais"><summary data-radai-frase>mais ajustes'
          u'</summary><div class="im-campos">'
        + _campo(u"im_z0", u"posição do primeiro corte (mm)",
                 texto % (u"im_z0", u'inputmode="decimal" value="0" '
                          u'oninput="imMudou()"'), nota=None)
        + _campo(u"im_como", u"como gravar",
                 u'<select id="im_como" onchange="imMudou()">%s</select>'
                 % _opcoes((u"sc", u"modalidade"),
                           {u"sc": u"Secondary Capture",
                            u"modalidade": u"Série da modalidade"}), nota=None)
        + u'</div></details>')
    visor = (
        u'<div><div class="im-visor dc-visor" id="im_visor"></div>'
        u'<div id="im_visor_msg" class="bg-msg" role="status" '
        u'aria-live="polite"></div></div>')
    ver = (
        u'<div class="im-ver">'
        u'<div class="im-medir">'
        u'<button type="button" class="ui-bt" id="im_medir" aria-pressed="false" '
        u'onclick="imMedir()"><span data-radai-frase>%s</span></button>'
        u'<span class="im-nota" id="im_medir_msg" role="status" '
        u'aria-live="polite"></span>'
        u'<div class="im-medir-mm" id="im_medir_mm_linha" hidden>'
        u'<label for="im_medir_mm"><span data-radai-frase>%s</span></label>'
        u'<input type="text" id="im_medir_mm" inputmode="decimal" '
        u'autocomplete="off" onkeydown="imMedirTecla(event)">'
        u'<button type="button" class="ui-bt" id="im_medir_usar" '
        u'onclick="imMedirUsar()"><span data-radai-frase>%s</span></button>'
        u'<button type="button" class="ui-bt" id="im_medir_cancelar" '
        u'onclick="imMedirFechar()"><span data-radai-frase>Cancelar</span>'
        u'</button></div></div>'
        u'<div id="im_ver_mpr"><div class="im-mpr">'
        u'<figure><div class="im-mpr-q" id="im_mpr_linha"></div>'
        u'<figcaption id="im_mpr_linha_rot"></figcaption></figure>'
        u'<figure><div class="im-mpr-q" id="im_mpr_coluna"></div>'
        u'<figcaption id="im_mpr_coluna_rot"></figcaption></figure></div>'
        u'<p class="pp-sub" data-radai-frase>O MPR mostra se a escala e a '
        u'espessura deformam a anatomia: com a escala errada, o que é redondo '
        u'sai achatado ou esticado.</p>'
        u'<p class="pp-sub" data-radai-frase>%s</p>'
        u'<p class="pp-sub" data-radai-frase>%s</p></div>'
        u'<div class="im-conf">'
        u'<button type="button" class="ui-bt" id="im_inverter" '
        u'aria-pressed="false" onclick="imInverter()"><span '
        u'data-radai-frase>%s</span></button>'
        u'<button type="button" class="ui-bt" id="im_conf_escala" '
        u'aria-pressed="false" onclick="imConfirmarEscala()"><span '
        u'id="im_conf_escala_t" data-radai-frase>%s</span></button>'
        u'<span class="im-nota" id="im_conf_estado" role="status" '
        u'aria-live="polite"></span>'
        u'<span class="im-nota" id="im_conf_nota" data-radai-frase>%s</span>'
        u'</div></div>' % (_esc(BOTAO_MEDIR), _esc(ROTULO_DO_TRACO),
                           _esc(BOTAO_USAR_NA_ESCALA), _esc(COMO_DESACHATAR),
                           _esc(NOTA_DA_ORDEM), _esc(BOTAO_INVERTER),
                           _esc(BOTAO_CONFIRMAR), _esc(NOTA_DA_CONFIRMACAO)))
    return (u'<div class="im-topo"><div class="im-campos">%s</div>%s</div>%s'
            u'<div id="im_mao" hidden><div class="im-ajuste" style="margin-top:16px">'
            u'<div class="im-campos">%s</div>%s</div></div>'
            u'<div id="im_aviso" class="bg-msg" role="status" aria-live="polite">'
            u'</div><div id="im_laudo"></div>'
            u'<p class="pp-sub im-frame" data-radai-frase>%s</p>'
            % (topo, visor, _deteccao(), campos, ver, NOTA_DO_FRAME))


def montar(app):
    from radai_leitura_ativa import executar, bilhete_de_rede
    _CACHE_VISUAL.montar(app,"imagem")
    from fastapi import Request
    from fastapi.responses import Response

    def _conferir_imagem(c, parar):
        s, _pasta = _ficha_visual(str(c.get("b") or ""), parar)
        if s is None:
            return {"erro": u"série não encontrada — carregue a pasta de novo"}
        laudo = radai_image.conferir(s, geometria_do_pedido(c), parar=parar)
        return {"achados": laudo["achados"],
                "pode_converter": laudo["pode_converter"],
                "decidiveis": sorted(radai_image.decidiveis(s))}

    @app.post("/api/imagem/laudo")
    async def _laudo(request: Request):
        try:
            c = await request.json() or {}
            return await executar(request, _conferir_imagem, c, rede=bilhete_de_rede(c.get("b")))
        except Exception as e:
            return {"erro": u"%s: %s" % (type(e).__name__, str(e)[:200])}

    def _previa_impl(b, k, parar=None):
        try:
            s, _pasta = _ficha_visual(b, parar)
            arqs = (s or {}).get("arquivos") or []
            if not arqs:
                return Response(status_code=404, content=b"")
            ki = int(k) if 0 <= int(k) < len(arqs) else len(arqs) // 2
            try:
                px = radai_image.ler_cinza(arqs[ki]["caminho"])
            except radai_image.Recusa as r:
                from urllib.parse import quote
                return Response(status_code=422, headers={
                    "X-RadAI-Erro": "Recusa",
                    "X-RadAI-Motivo": quote(str(r)[:300], safe="")})
            passo = passo_da_previa(max(px.shape))
            if passo > 1:
                px = px[::passo, ::passo]
            import radai_recon3d
            return Response(content=radai_recon3d.para_png(px, 128, 256),
                            media_type="image/png",
                            headers={"Cache-Control": "no-store",
                                     "X-RadAI-Corte": str(ki),
                                     "X-RadAI-Cortes": str(len(arqs))})
        except Exception as e:
            return Response(status_code=500,
                            headers={"X-RadAI-Erro": type(e).__name__,
                                     "X-RadAI-Motivo": type(e).__name__})

    @app.get("/api/imagem/previa")
    async def _previa(request: Request, b: str = "", k: int = -1):
        return await executar(request, _previa_impl, b, k, rede=bilhete_de_rede(b))

    def _mpr_impl(b, corte, er, ec, entre, ori, inv, parar=None):
        try:
            s, vol, passo = _volume(b, parar)
            if s is None:
                return Response(status_code=404, content=b"")
            if vol.shape[0] < 2:
                return Response(status_code=422, content=b"")
            px = radai_image.mpr(vol, passo, "coluna" if corte == "coluna"
                                 else "linha", er, ec, entre, ori,
                                 inverter=int(inv) == 1)
            import radai_recon3d
            return Response(content=radai_recon3d.para_png(px, 128, 256),
                            media_type="image/png",
                            headers={"Cache-Control": "no-store",
                                     "X-RadAI-Linhas": str(px.shape[0]),
                                     "X-RadAI-Colunas": str(px.shape[1])})
        except radai_image.Recusa:
            return Response(status_code=422, content=b"")
        except Exception as e:
            return Response(status_code=500,
                            headers={"X-RadAI-Erro": type(e).__name__})

    @app.get("/api/imagem/mpr")
    async def _mpr(request: Request, b: str = "", corte: str = "linha", er: float = 0.0,
                   ec: float = 0.0, entre: float = 0.0, ori: str = "axial", inv: int = 0):
        return await executar(request, _mpr_impl, b, corte, er, ec, entre, ori, inv, rede=bilhete_de_rede(b))

    @app.post("/api/imagem/escala/iniciar")
    async def _escala_iniciar(request: Request):
        try:
            c = await request.json() or {}
            return await executar(request, _iniciar_escala, c, rede=bilhete_de_rede(c.get("b")))
        except Exception as e:
            return {"erro": u"%s: %s" % (type(e).__name__, str(e)[:200])}

    @app.get("/api/imagem/escala/estado")
    def _escala_estado(j: str = ""):
        job = _tarefa_da_escala(j)
        if job is None:
            return {"sumiu": True}
        return {"fim": job["fim"], "fase": job["fase"], "espera": job["espera"],
                "pct": int(100 * job["fracao"]), "erro": job["erro"],
                "cancelada": job["fim"] and job["parar"].is_set(),
                "resultado": job.get("resultado") if job["fim"] else None}

    @app.post("/api/imagem/escala/cancelar")
    async def _escala_cancelar(request: Request):
        job = _tarefa_da_escala((await request.json() or {}).get("j"))
        if job:
            job["parar"].set()
            _esquecer_escala(job["j"])
        return {"ok": bool(job)}

    @app.get("/api/imagem/escala/fusao")
    def _escala_fusao(j: str = "", eixo: int = 0, k: int = 0, esc: float = 0.0,
                      entre: float = 0.0, inv: int = 0):
        job = _tarefa_da_escala(j)
        if not job or not (job.get("resultado") or {}).get("planos"):
            return Response(status_code=404)
        if eixo not in (0, 1, 2) or not (.01 <= esc <= 20 and .05 <= entre <= 100):
            return Response(status_code=422)
        try:
            png = _CACHE_DA_ESCALA.usar(_fundir_escala)(job, eixo, k, esc, entre, inv == 1)
        except radai_image.Recusa:
            return Response(status_code=404)
        except Exception as e:
            return Response(status_code=500, headers={"X-RadAI-Erro": type(e).__name__})
        return Response(content=png, media_type="image/png",
                        headers={"Cache-Control": "no-store"})

    return app
