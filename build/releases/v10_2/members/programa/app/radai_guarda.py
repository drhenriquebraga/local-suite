# -*- coding: utf-8 -*-
"""O que já foi segmentado de uma série, guardado ao lado dela em _RadAI/redes.

Três coisas: o mapa cru de cada rede (`redes`), a entrega pronta de uma escolha (`entregas`) e a lista do que está
feito (`guarda.json`). O NIfTI das estruturas acabadas fica em _RadAI/estudo e é de `radai_estudo_formato`.
Tudo aqui é rascunho sujeito a revisão médica.
"""
import gzip
import hashlib
import json
import os
import re
import secrets
import shutil
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar

FORMATO = 1
PASTA = ("_RadAI", "redes")
LISTA = "guarda.json"
INDICE_SEM_PASTA_DIAS = 90
FOLGA_GB = 5.0
TETO_DA_SERIE_GB = 2.0

PRONTO, SEM_ACHADO, FALHOU, NAO_CABE = "pronto", "sem_achado", "falhou", "nao_cabe"
FEITOS = (PRONTO, SEM_ACHADO, NAO_CABE)

NUVEM, DESTINO, SEM_ESPACO, SEM_ESCRITA = "nuvem", "destino", "sem_espaco", "sem_escrita"
SEM_GRADE = "sem_grade"

PASSAGEIRAS = frozenset((NUVEM, DESTINO, SEM_ESPACO, SEM_ESCRITA))


class Recusada(RuntimeError):
    """A pasta da série não aceita a guarda agora; `motivo` é uma das constantes acima."""

    def __init__(self, motivo):
        super().__init__("Nada pode ser guardado ao lado desta série.")
        self.motivo = motivo


ENTREGA, FICHA = "rt.gz", "dados.json"
VEZ_VALE_S = 600
MAX_LISTA = 1 << 24
_CODIGO = re.compile(r"[0-9a-f]{64}")

_SO_DA_ENTREGA = ("entrega_seletiva_828", "device", "rotulos_vigiados", "rotulos_reserva")
_VERSOES = ("versao_do_cache", "codigo_da_grade", "totalsegmentator", "nnunetv2", "pesos", "envelope", "bibliotecas",
            "formato_da_guarda", "motor")

_SERIE = ContextVar("guarda_da_serie", default=None)
_TRAVA = threading.RLock()
_DESTINOS, _IMAGENS, _OPCOES = {}, {}, {}




def base(pasta, uid):
    """Caminho de _RadAI/redes/<16 do sha1 do uid>, com o prefixo de caminho longo. Não cria nada."""
    from radai_bridge_entrada import _com_prefixo
    return _com_prefixo(os.path.join(str(pasta), *PASTA, hashlib.sha1(str(uid).encode("ascii")).hexdigest()[:16]))


def autorizada():
    """True quando a pessoa aprovou o Watcher nesta estação. Sem isso, nenhum arquivo novo vai à pasta do paciente."""
    import radai_config
    return str(radai_config.chave_configurada("WATCHER_APROVADO") or "").strip() == "1"


def _recusa_do_destino(pasta):
    import radai_estudo_formato as formato
    chave = os.path.normcase(os.path.abspath(str(pasta)))
    with _TRAVA:
        dito, quando = _DESTINOS.get(chave, ("", 0.0))
    if quando and time.time() - quando < 60:
        return dito
    try:
        formato._recusar_destino(str(pasta))
        dito = ""
    except formato.Recusa as erro:
        dito = NUVEM if erro.codigo == "NUVEM" else DESTINO
    except (OSError, ValueError):
        dito = DESTINO
    if not dito and not os.access(str(pasta), os.W_OK):
        dito = SEM_ESCRITA
    with _TRAVA:
        if len(_DESTINOS) > 500:
            _DESTINOS.clear()
        _DESTINOS[chave] = (dito, time.time())
    return dito


def recusa(pasta, bytes_novos=0):
    """"" quando a pasta aceita a guarda; senão NUVEM, DESTINO, SEM_ESPACO ou SEM_ESCRITA."""
    dito = _recusa_do_destino(pasta)
    if dito:
        return dito
    try:
        livre = shutil.disk_usage(str(pasta)).free
    except OSError:
        return SEM_ESCRITA
    return SEM_ESPACO if livre < float(bytes_novos) + FOLGA_GB * 1e9 else ""


def _motivo(erro):
    import errno
    return SEM_ESPACO if getattr(erro, "errno", None) in (errno.ENOSPC, errno.EDQUOT) else SEM_ESCRITA


def _escrever_json(caminho, dado):
    from radai_estudo_formato import _escrever, _insistir
    novo = "%s.%d.%s.parcial" % (caminho, os.getpid(), secrets.token_hex(2))
    try:
        _escrever(novo, json.dumps(dado, ensure_ascii=False).encode("utf-8"))
        _insistir(os.replace, novo, caminho)
    finally:
        if os.path.exists(novo):
            os.remove(novo)


def _ler_json(caminho):
    try:
        with open(caminho, "rb") as f:
            dado = json.loads(f.read(MAX_LISTA))
        return dado if isinstance(dado, dict) else None
    except (OSError, ValueError, RecursionError):
        return None




@contextmanager
def por_serie(pasta, uid, ler=True, gravar=True):
    """Arma a guarda para o que rodar dentro do bloco, neste processo e nesta linha de execução."""
    ficha = _SERIE.set({"pasta": str(pasta), "uid": str(uid), "ler": bool(ler), "gravar": bool(gravar)})
    try:
        yield
    finally:
        _SERIE.reset(ficha)


def armar(dado):
    """No processo filho, que vive só para uma série: a mesma guarda de `serie_em_curso()` de quem o abriu."""
    _SERIE.set(dict(dado))


def serie_em_curso():
    """{"pasta", "uid", "ler", "gravar"} ou None. Vai no pedido do processo filho do acabamento."""
    dado = _SERIE.get()
    return dict(dado) if dado else None




def receita_da_guarda(receita, base_pesos=None):
    """A receita do cache por tarefa sem o que muda de uma estação para outra nem a seleção da entrega."""
    import radai_cache_tasks as _ct
    rec = {k: v for k, v in (receita or {}).items() if k not in _SO_DA_ENTREGA}
    if "task" in rec:
        # GUARDA: a data do arquivo muda em cada instalação; com ela, uma estação nunca aproveitaria a outra.
        rec["pesos"] = base_pesos or _ct.impressao_dos_pesos(
            rec["task"], bool(rec.get("body_seg")), rec.get("dataset_base"), rec.get("body_dataset") == 299, com_data=False)
    return dict(rec, formato_da_guarda=FORMATO)


def _familia(impressao, tarefa, rec):
    """A mesma tarefa no mesmo campo, qualquer que seja a versão da rede."""
    import radai_cache_tasks as _ct
    return _ct.chave(impressao, tarefa, {k: v for k, v in rec.items() if k not in _VERSOES})


def ler_mapa(impressao_volume, tarefa, receita):
    """(mapa int16, meta) ou None. None também quando não há série armada ou ela pediu para não ler."""
    import radai_cache_tasks as _ct
    serie = _SERIE.get()
    if not serie or not serie["ler"]:
        return None
    chave = _ct.chave(impressao_volume, tarefa, receita_da_guarda(receita))
    lido = _ct.ler(chave, os.path.join(base(serie["pasta"], serie["uid"]), "redes"))
    return lido if lido and lido[1].get("guarda") == chave else None


def gravar_mapa(impressao_volume, tarefa, receita, mapa, meta):
    """(ok, motivo). O mapa vai inteiro, com todos os rótulos da rede."""
    import radai_cache_tasks as _ct
    serie = _SERIE.get()
    if not serie or not serie["gravar"]:
        return False, ""
    # GUARDA: só mapa de rótulos vai à pasta do paciente. A imagem tem valor negativo e a probabilidade é fracionária: as duas pesam dezenas de vezes mais.
    if getattr(getattr(mapa, "dtype", None), "kind", "") not in ("u", "i", "b") or (mapa.dtype.kind == "i" and mapa.size and mapa.min() < 0):
        return False, ""
    motivo = recusa(serie["pasta"], getattr(mapa, "nbytes", 0))
    if motivo:
        return False, motivo
    rec = receita_da_guarda(receita)
    chave, familia = _ct.chave(impressao_volume, tarefa, rec), _familia(impressao_volume, tarefa, rec)
    raiz = os.path.join(base(serie["pasta"], serie["uid"]), "redes")
    try:
        os.makedirs(raiz, exist_ok=True)
        _ct.por_no_lugar(raiz, chave, mapa, dict(meta or {}, guarda=chave, tarefa=tarefa, familia=familia))
    except (OSError, ValueError, TypeError) as erro:
        return False, _motivo(erro)
    for nome in os.listdir(raiz):
        if nome != chave and _CODIGO.fullmatch(nome):
            if (_ler_json(os.path.join(raiz, nome, _ct.ARQUIVO_DA_META)) or {}).get("familia") == familia:
                shutil.rmtree(os.path.join(raiz, nome), ignore_errors=True)
    _caber(serie["pasta"], serie["uid"], poupar=chave)
    return True, ""


def _guardados(raiz):
    """[(uso mais recente, bytes, pasta)] dos mapas e das entregas da série, do mais antigo para o mais novo."""
    import radai_cache_tasks as _ct
    return sorted(e for parte in ("redes", "entregas") for e in _ct._entradas(os.path.join(raiz, parte)))


def _peso(raiz):
    """Bytes de tudo o que está dentro da pasta; zero quando ela não existe."""
    total, pilha = 0, [raiz]
    while pilha:
        try:
            with os.scandir(pilha.pop()) as itens:
                for i in itens:
                    if i.is_dir(follow_symlinks=False):
                        pilha.append(i.path)
                    else:
                        total += i.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


def tamanho(pasta, uid):
    """{"redes", "estudo"}: quantos bytes a série ocupa em _RadAI, nos mapas e entregas e no NIfTI das estruturas."""
    import radai_estudo_formato as formato
    return {"redes": _peso(base(pasta, uid)), "estudo": _peso(formato.base(pasta, uid))}


def _caber(pasta, uid, poupar=""):
    """Acima do teto da série, saem os usados há mais tempo."""
    itens = _guardados(base(pasta, uid))
    total = sum(t for _q, t, _d in itens)
    for _quando, tamanho, caminho in itens:
        if total <= TETO_DA_SERIE_GB * 1e9:
            break
        if os.path.basename(caminho) != poupar:
            shutil.rmtree(caminho, ignore_errors=True)
            total -= tamanho




def _opcoes(modalidade):
    """O que a tela oferece agora. Vale um minuto: montar a lista abre a pasta de cada peso."""
    import radai_batch
    with _TRAVA:
        dado, quando = _OPCOES.get(modalidade, (None, 0.0))
    if dado is None or time.time() - quando > 60:
        dado = radai_batch.opcoes_da_tela(modalidade)
        with _TRAVA:
            _OPCOES[modalidade] = (dado, time.time())
    return dado


def como_a_tela(serie):
    """A carga de protocolo com as chaves que a tela mandaria. A que já traz chaves, ou não é de protocolo, volta igual."""
    import radai_batch
    import radai_modes as md
    s = dict(serie or {})
    if md.normalizar_modo(s.get("modo")) != md.MODO_PERSO or radai_batch.e_estudo(s) or s.get("so_achados") \
            or s.get("tasks") or s.get("tasks_marcadas") or s.get("protocolo_proprio") or s.get("personalizado_derivado") \
            or s.get("protocolos_3d") or not s.get("protocolos"):
        return s
    pedidos = set(md.normalizar_escolhidas(s["protocolos"]))
    d = _opcoes(md._modalidade(s.get("modalidade") or "CT"))
    por = {t["task"]: t for t in d["tasks"]}
    ligadas, do_protocolo, quer = set(), set(), set()
    # GUARDA: espelho de `ligarProtocolo`, `tasksLigadas` e `payloadDaSerie`, da tela. Se divergirem, a escolha preparada deixa de ser a pedida.
    for p in d["protocolos"]:
        if p["cod"] not in pedidos:
            continue
        do_protocolo.update(p.get("tasks") or ())
        quer.update((*(p.get("tasks") or ()), *(p.get("motores") or ())))
        for t in (*(p.get("tasks") or ()), *(p.get("motores") or ())):
            item = por.get(t)
            if item and item.get("permitida") is not False and (not item.get("achado") or t in (p.get("achados") or ())):
                ligadas.add(t)
    fabrica = () if pedidos <= set(d["protocolos_sem_extras_de_tronco"]) else \
        [t for t in d["ligadas_de_fabrica"] if t in quer]
    ligadas.update(t for t in fabrica if t in por and not por[t].get("achado") and por[t].get("permitida") is not False)
    ligadas.update(k for t in list(ligadas) for k in (por[t].get("leva") or ()))
    s["tasks"] = {t: int(t in ligadas) for t, item in por.items() if not item.get("complemento")
                  and not (t in fabrica and t in ligadas and t not in do_protocolo)}
    s["tasks_marcadas"] = []
    return s


def _instalados(modalidade):
    """As tarefas da tela cujo peso está nesta estação: instalar um peso muda o que a mesma escolha entrega."""
    d = _opcoes(modalidade)
    return sorted(t["task"] for t in d["tasks"] if t.get("instalado", True) is not False and t.get("permitida") is not False)


def assinatura_da_escolha(serie):
    """Texto de 64 dígitos da escolha efetiva da série, com nomes, cores, TPS, suavização e receita do acabamento."""
    import engine
    import radai_batch as lote
    import radai_config
    import radai_modes as md
    s = lote._com_escolhas_da_tela({"series": [como_a_tela(serie)]})[0]
    for k in ("esforco", "fast_nivel", "fast_tc_mm"):
        if (serie or {}).get(k):
            s[k] = serie[k]
    s = lote._congelar_fast(s)
    e = lote.escolha_da_serie(s)
    ct = e["modalidade"] == "CT"
    perso = e["modo"] == md.MODO_PERSO
    tarefas = {t: int(bool(on)) for t, on in e["tasks"].items()}
    for t in lote.COMPLEMENTOS_CT:

        if tarefas.get(t) == 1 and t not in e["tasks_marcadas"]:
            tarefas.pop(t)
    dado = dict(
        formato=FORMATO, receita=str(engine.VERSAO_DA_RECEITA_POS), modo=e["modo"], modalidade=e["modalidade"],
        estudo=bool(e.get("estudo_anatomico")), pelve_do_estudo=e.get("pelve_do_estudo") or "",
        protocolos=sorted(e["protocolos"]), protocolos_3d=sorted(e["protocolos_3d"]),
        proprio=lote.protocolo_proprio_da_escolha(e), derivado=bool(e["personalizado_derivado"]), origem=s.get("origem_personalizada") or {},
        tarefas=tarefas, marcadas=sorted(e["tasks_marcadas"]), comparacao=sorted(k for k, on in e["comparacao"].items() if on),
        fora=sorted(e["oar_fora"]), full=bool(e["anatomia_geral_full"]), so_achados=bool(e["so_achados"]),
        achado_declarado=bool(e["achado_declarado"]) and bool(e["protocolo_proprio"]),
        vertebras=sorted(e["vertebras_alvo"]), so_as_marcadas=bool(e["vertebras_so_marcadas"]), pelve=e.get("pelve_c19"),
        mama_drenagens=sorted(e.get("mama_drenagens") or ()),
        **({"neuro_papeis": s["neuro_papeis"]} if s.get("neuro_papeis") else {}),
        esforco=e["esforco"] if ct else "", acabamento=e["acabamento"] if perso and not ct else "",
        fast=e["fast_nivel"] if perso and not ct and e["acabamento"] == "fast" else 0,
        nomes=radai_config.ler_nomes(), tps=str(engine.tps_destino()),
        suavizar=float(lote._CFG.get("suavizar_mm", 1.0) or 0), recorte=lote.recorte_no_corpo_da_estacao(),
        instalados=_instalados(e["modalidade"]))
    return hashlib.sha256(json.dumps(dado, sort_keys=True, ensure_ascii=True, default=sorted).encode("ascii")).hexdigest()


def guardar_entrega(pasta, uid, assinatura, codigo, rt, dados):
    """(ok, motivo). `rt` é o caminho do RTSTRUCT conferido; `dados` leva chaves, origem, estruturas e campos do done."""
    import engine
    import radai_cache_tasks as _ct
    if not _CODIGO.fullmatch(str(assinatura or "")):
        return False, ""
    imagem = imagem_da_serie(pasta, uid)
    motivo = recusa(pasta, os.path.getsize(rt)) if imagem else DESTINO
    if motivo:
        return False, motivo
    raiz = os.path.join(base(pasta, uid), "entregas")
    tmp = os.path.join(raiz, "_gravando_%s_%d" % (assinatura[:12], os.getpid()))
    try:
        os.makedirs(raiz, exist_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        os.mkdir(tmp)
        with open(rt, "rb") as de, gzip.open(os.path.join(tmp, ENTREGA), "wb", 6) as para:
            shutil.copyfileobj(de, para, 1 << 20)
        ficha = dict(dados or {}, codigo=str(codigo), receita=str(engine.VERSAO_DA_RECEITA_POS), imagem=imagem,
                     assinatura=assinatura, bytes=os.path.getsize(os.path.join(tmp, ENTREGA)))
        _escrever_json(os.path.join(tmp, FICHA), ficha)
        _ct.trocar_pasta(tmp, os.path.join(raiz, assinatura))
    except (OSError, ValueError, TypeError) as erro:
        shutil.rmtree(tmp, ignore_errors=True)
        return False, _motivo(erro)
    for nome in os.listdir(raiz):
        if nome != assinatura and _CODIGO.fullmatch(nome) \
                and (_ler_json(os.path.join(raiz, nome, FICHA)) or {}).get("receita") != ficha["receita"]:
            shutil.rmtree(os.path.join(raiz, nome), ignore_errors=True)
    _caber(pasta, uid, poupar=assinatura)
    return True, ""


def entrega_pronta(pasta, uid, assinatura):
    """{"arquivo", "codigo", "dados"} ou None. O arquivo é um .gz; quem usa o abre em pasta temporária da estação."""
    import engine
    if not _CODIGO.fullmatch(str(assinatura or "")):
        return None
    d = os.path.join(base(pasta, uid), "entregas", assinatura)
    dados, arquivo = _ler_json(os.path.join(d, FICHA)), os.path.join(d, ENTREGA)
    try:
        if not dados or dados.get("receita") != engine.VERSAO_DA_RECEITA_POS or os.path.getsize(arquivo) != dados.get("bytes"):
            return None
        os.utime(d, None)
    except OSError:
        return None
    return {"arquivo": arquivo, "codigo": dados.get("codigo") or "", "dados": dados}




def _arquivos_da_pasta(pasta):
    """Resumo barato da pasta: nome, tamanho e data de cada arquivo, sem abrir nenhum."""
    h, n = hashlib.sha256(), 0
    with os.scandir(str(pasta)) as itens:
        for i in sorted(itens, key=lambda x: x.name):
            if i.is_file() and not i.name.upper().startswith("RS"):
                st = i.stat()
                h.update(("%s|%d|%d\n" % (i.name, st.st_size, st.st_mtime_ns)).encode("utf-8", "replace"))
                n += 1
    return h.hexdigest() if n else ""


def imagem_da_serie(pasta, uid):
    """{"cortes", "cortes_soma"} das imagens que estão na pasta agora; {} quando elas não formam uma grade única."""
    import radai_estudo_formato as formato
    chave = (os.path.normcase(os.path.abspath(str(pasta))), str(uid))
    try:
        lista = _arquivos_da_pasta(pasta)
        with _TRAVA:
            antes = _IMAGENS.get(chave)
        if lista and antes and antes[0] == lista:
            return dict(antes[1])
        geo = formato.serie(pasta, uid)
    except (formato.Recusa, ValueError, OSError, AttributeError, TypeError, KeyError):
        return {}
    h = geo["headers"][0]
    imagem = dict(cortes=len(geo["headers"]), cortes_soma=formato._soma_dos_cortes(geo))
    with _TRAVA:
        if len(_IMAGENS) > 2000:
            _IMAGENS.clear()
        _IMAGENS[chave] = (lista, dict(imagem), dict(
            pid=str(h.get("PatientID") or ""), date=str(h.get("StudyDate") or h.get("SeriesDate") or ""),
            modalidade=str(h.get("Modality") or "")))
    return imagem


def _lista(pasta, uid):
    dado = _ler_json(os.path.join(base(pasta, uid), LISTA))
    if not dado or not isinstance(dado.get("passos"), dict) or type(dado.get("formato")) is not int or dado["formato"] > FORMATO:
        return {}
    return dado


def estado(pasta, uid):
    """A lista da série; {} quando não há, quando as imagens mudaram ou quando ela é de versão mais nova."""
    dado = _lista(pasta, uid)
    if not dado or not dado.get("imagem"):
        return dado
    return dado if imagem_da_serie(pasta, uid).get("cortes_soma") == dado["imagem"].get("cortes_soma") else {}


def anotar(pasta, uid, imagem=None, regioes=None, perfil_pelve=None, passo=None, resultado=None, base_rm=None, neuro=None):
    """Grava na lista, de uma vez, a imagem, as regiões ou o resultado de um passo. Devolve bool."""
    import engine
    if recusa(pasta):
        return False
    raiz = base(pasta, uid)
    alvo = os.path.join(raiz, LISTA)
    with _TRAVA:
        dado, agora = _lista(pasta, uid), dict(imagem or imagem_da_serie(pasta, uid))
        if dado.get("imagem") and dado["imagem"].get("cortes_soma") != agora.get("cortes_soma"):
            for parte in ("redes", "entregas"):
                shutil.rmtree(os.path.join(raiz, parte), ignore_errors=True)
            dado = {}
        dado = dict(dado or {"passos": {}}, formato=FORMATO, imagem=agora)
        if passo:
            dado.pop("limpa", None)
        with _TRAVA:
            cabeca = (_IMAGENS.get((os.path.normcase(os.path.abspath(str(pasta))), str(uid))) or (None, None, {}))[2]
        if cabeca.get("modalidade"):
            dado["modalidade"] = cabeca["modalidade"]
        for nome, valor in (("regioes", regioes), ("base_rm", base_rm), ("neuro", neuro)):
            if valor is not None:
                dado[nome] = list(valor)
        if perfil_pelve is not None:
            dado["perfil_pelve"] = str(perfil_pelve)
        if passo:
            receita, antes = str(engine.VERSAO_DA_RECEITA_POS), dado["passos"].get(passo) or {}
            novo = dict(resultado or {})
            feitas = int(antes.get("tentativas") or 0) if antes.get("receita") == receita else 0
            dado["passos"][passo] = dict(novo, receita=receita, tentativas=feitas + 1,
                                         quando=time.strftime("%Y-%m-%dT%H:%M:%S"), maquina=os.environ.get("COMPUTERNAME", ""))
        try:
            os.makedirs(raiz, exist_ok=True)
            _escrever_json(alvo, dado)
        except (OSError, TypeError, ValueError):
            return False
    _por_no_indice(pasta, uid, dado, cabeca)
    return True


def rodada_pronta(dado):
    """A rodada mais alta que não tem mais nada por fazer nesta receita; 0 quando a primeira ainda não acabou."""
    import engine
    import radai_rodadas
    if "regioes" not in dado:
        return 0
    falta = radai_rodadas.proximo_passo(dado.get("modalidade") or "CT", dado, engine.VERSAO_DA_RECEITA_POS)
    return falta["rodada"] - 1 if falta else radai_rodadas.RODADAS[-1]


def resumo(pasta, uid):
    """{"rodada", "prontas": [códigos], "editadas": n, "quando"} para a tela; {} quando não há nada guardado."""
    import engine
    import radai_estudo_formato as formato
    dado = estado(pasta, uid)
    estudo = formato.resumo(pasta, uid) or {}
    if not dado:
        editadas = int(estudo.get("editadas") or 0)
        return {"rodada": 0, "prontas": [], "editadas": editadas, "quando": ""} if editadas else {}
    prontas = {c: p for c, p in dado["passos"].items()
               if p.get("estado") == PRONTO and p.get("receita") == engine.VERSAO_DA_RECEITA_POS}
    return {"rodada": rodada_pronta(dado), "prontas": sorted(prontas, key=lambda c: prontas[c].get("quando") or ""),
            "editadas": int(estudo.get("editadas") or 0), "quando": max((p.get("quando") or "" for p in prontas.values()), default="")}




def _indice():
    import radai_queue_state
    return os.path.join(radai_queue_state.pasta_da_fila(), "watcher_series.json")


def _medidas(pasta, uid, dado):
    """O que a série mostra nas listas, lido uma vez aqui para que nenhuma tela abra a pasta de cada paciente."""
    import radai_estudo_formato as formato
    estudo, ocupa = formato.resumo(pasta, uid) or {}, tamanho(pasta, uid)
    return dict(modalidade=dado.get("modalidade") or "", rodada=rodada_pronta(dado),
                cortes=int((dado.get("imagem") or {}).get("cortes") or 0), estruturas=int(estudo.get("total") or 0),
                editadas=int(estudo.get("editadas") or 0), bytes=ocupa["redes"] + ocupa["estudo"], bytes_limpar=ocupa["redes"],
                limpa=bool(dado.get("limpa")))


def _por_no_indice(pasta, uid, dado, cabeca=None):
    """`cabeca` é o que saiu do cabeçalho das imagens; sem ela, ficam o registro e a data que a linha já tinha."""
    try:
        medidas = _medidas(pasta, uid, dado)
        with _TRAVA:
            lista = _ler_json(_indice()) or {}
            antes = lista.get(str(uid)) if isinstance(lista.get(str(uid)), dict) else {}
            cabeca = cabeca if cabeca is not None else antes
            lista[str(uid)] = dict(medidas, pasta=str(pasta), pid=cabeca.get("pid", ""), date=cabeca.get("date", ""),
                                   quando=time.strftime("%Y-%m-%dT%H:%M:%S") if cabeca is not antes else antes.get("quando") or "")
            os.makedirs(os.path.dirname(_indice()), exist_ok=True)
            _escrever_json(_indice(), lista)
    except (OSError, ValueError, TypeError, KeyError):
        pass


def medir_de_novo(pasta, uid):
    """Atualiza estruturas, edições e tamanho da série na lista da estação, quando ela está lá."""
    dado = _lista(pasta, uid)
    if dado and str(uid) in (_ler_json(_indice()) or {}):
        _por_no_indice(pasta, uid, dado)


def listar(parar=None):
    """As séries que esta estação preparou: `uid`, `pasta`, `pid`, `date`, `quando` e o que `_medidas` diz."""
    fora = []
    for uid, item in (_ler_json(_indice()) or {}).items():
        if parar and parar():
            break
        if isinstance(item, dict) and os.path.isfile(os.path.join(base(item.get("pasta") or "", uid), LISTA)):
            if "bytes" not in item:
                medir_de_novo(item["pasta"], uid)
                item = (_ler_json(_indice()) or {}).get(uid) or item
            fora.append(dict(item, uid=uid))
    return sorted(fora, key=lambda i: str(i.get("quando") or ""), reverse=True)


def ocupado():
    """{"series", "bytes", "bytes_limpar"} do que a estação guardou, só pela lista dela."""
    itens = [i for i in (_ler_json(_indice()) or {}).values() if isinstance(i, dict)]
    return {"series": len(itens), "bytes": sum(int(i.get("bytes") or 0) for i in itens),
            "bytes_limpar": sum(int(i.get("bytes_limpar") or 0) for i in itens)}


def limpar(uid):
    """Tira os mapas e as cópias de RTSTRUCT da série, a pedido da pessoa. O NIfTI das estruturas fica. Devolve os bytes livres.

    A série fica marcada: o Watcher não a prepara de novo sozinho."""
    pasta = str(((_ler_json(_indice()) or {}).get(str(uid)) or {}).get("pasta") or "")
    if not pasta or _recusa_do_destino(pasta):
        return 0
    raiz = base(pasta, uid)
    antes = _peso(raiz)
    for parte in ("redes", "entregas"):
        shutil.rmtree(os.path.join(raiz, parte), ignore_errors=True)
    with _TRAVA:
        dado = _lista(pasta, uid)
        if dado:
            try:
                _escrever_json(os.path.join(raiz, LISTA), dict(dado, passos={}, limpa=True))
            except OSError:
                pass
            _por_no_indice(pasta, uid, dict(dado, passos={}, limpa=True))
    return max(0, antes - _peso(raiz))




def _pedido_de_vez(pasta, uid):
    from radai_bridge_entrada import _com_prefixo
    if not re.fullmatch(r"[0-9.]{1,64}", str(uid)):
        raise ValueError("SeriesInstanceUID fora do formato")
    return _com_prefixo(os.path.join(str(pasta), "_RadAI", "%s.vez.json" % uid))


def pedir_vez(pasta, uid):
    """Deixa ao lado da trava do Watcher de outra estação o pedido de quem mandou rodar à mão. Devolve bool."""
    try:
        _escrever_json(_pedido_de_vez(pasta, uid), dict(quando=time.time(), maquina=os.environ.get("COMPUTERNAME", "")))
        return True
    except (OSError, ValueError):
        return False


def pediram_a_vez(pasta, uid):
    """True quando outra estação pediu esta série há menos de 10 minutos."""
    try:
        d = _ler_json(_pedido_de_vez(pasta, uid)) or {}
        return d.get("maquina") != os.environ.get("COMPUTERNAME", "") and abs(time.time() - float(d.get("quando") or 0)) < VEZ_VALE_S
    except (TypeError, ValueError, OSError):
        return False


def limpar_pedido(pasta, uid):
    """Tira o pedido depois de atendido. Devolve bool."""
    try:
        os.remove(_pedido_de_vez(pasta, uid))
        return True
    except (OSError, ValueError):
        return False




def faxina(agora=None, parar=None):
    """Tira a gravação que ficou pela metade e a linha de pasta que não existe mais. O que está pronto não tem prazo."""
    agora, apagadas, livrou, tirar = agora or time.time(), 0, 0, []
    for uid, item in (_ler_json(_indice()) or {}).items():
        if parar and parar():
            break
        pasta = str((item or {}).get("pasta") or "") if isinstance(item, dict) else ""
        if not pasta or not os.path.isdir(pasta):

            if not pasta or time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(agora - INDICE_SEM_PASTA_DIAS * 86400)) > str(item.get("quando") or ""):
                tirar.append(uid)
            continue
        raiz = base(pasta, uid)
        for quando, tamanho, caminho in _guardados(raiz):
            if agora - quando > 3600 and not _CODIGO.fullmatch(os.path.basename(caminho)):
                shutil.rmtree(caminho, ignore_errors=True)
                apagadas, livrou = apagadas + 1, livrou + tamanho
        if not _guardados(raiz) and not os.path.isfile(os.path.join(raiz, LISTA)):
            tirar.append(uid)
    try:
        if tirar:
            with _TRAVA:
                lista = _ler_json(_indice()) or {}
                _escrever_json(_indice(), {u: i for u, i in lista.items() if u not in tirar})
    except OSError:
        pass
    return {"apagadas": apagadas, "livrou_mb": round(livrou / 2 ** 20, 1)}
