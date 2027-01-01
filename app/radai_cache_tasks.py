# -*- coding: utf-8 -*-
import hashlib
import json
import os
import shutil
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
from pathlib import Path

NOME_DA_PASTA = "cache_tasks"
TTL_DIAS = 14
TETO_GB = 20.0
FOLGA_DO_DISCO_GB = 5.0
VERSAO_DO_CACHE = 1
ARQUIVO_DOS_ROTULOS = "rotulos.npz"
ARQUIVO_DA_META = "meta.json"
_IMPRESSOES_DE_VOLUME = {}
_ARMADO = [False]
_SO_NA_GUARDA = ContextVar("cache_so_na_guarda", default=False)


def armar(sim=True):
    _ARMADO[0] = bool(sim)


def armado():
    return bool(_ARMADO[0]) and not _SO_NA_GUARDA.get()


@contextmanager
def so_na_guarda():
    """Dentro do bloco, o cache desta estação não é lido nem escrito: vale só o que está ao lado da série."""
    # GUARDA: o cache da estação guarda só os rótulos lidos; aproveitado no preparo, o mapa inteiro nunca seria gravado.
    ficha = _SO_NA_GUARDA.set(True)
    try:
        yield
    finally:
        _SO_NA_GUARDA.reset(ficha)


def pasta():
    bruto = (os.environ.get("RADAI_CACHE_TASKS_DIR") or "").strip().strip('"')
    if bruto:
        return Path(bruto)
    import radai_archive
    return Path(radai_archive.raiz()).parent / NOME_DA_PASTA


def _pastas_clinicas():
    saida = []
    try:
        import radai_config
        for k in ("ROOT", "OUT_DIR"):
            v = radai_config.chave_configurada(k)
            if v:
                saida.append(v)
    except Exception:
        pass
    return saida


def _dentro(p, raiz):
    try:
        a = os.path.normcase(os.path.abspath(str(p)))
        b = os.path.normcase(os.path.abspath(str(raiz)))
        return os.path.commonpath([a, b]) == b
    except Exception:
        return False


def conferir_pasta(p=None, clinicas=None):
    p = Path(p) if p is not None else pasta()
    try:
        import radai_archive
        sinc, _marca = radai_archive.em_pasta_sincronizada(str(p))
        if sinc:
            return False, (u"a pasta do cache sincroniza com a nuvem (%s): o "
                           u"cache fica desligado — dado derivado de paciente "
                           u"nao sai da estacao" % p)
        # GUARDA: mapa de rotulos de paciente nao vai a pasta de rede nem a
        # arvore das series (escrita no share exige combinar com a TI).
        if radai_archive._e_rede(str(p)):
            return False, (u"a pasta do cache e de rede: o cache fica "
                           u"desligado — dado derivado de paciente fica no "
                           u"disco desta estacao")
        for c in (_pastas_clinicas() if clinicas is None else clinicas):
            if _dentro(p, c):
                return False, (u"a pasta do cache fica dentro da pasta das "
                               u"series (ROOT ou OUT_DIR): o cache fica "
                               u"desligado")
    except Exception as e:
        return False, u"nao consegui conferir a pasta do cache (%s)" % (
            type(e).__name__,)
    return True, u""


def impressao_do_volume(img):
    import weakref
    chave = id(img)
    guardada = _IMPRESSOES_DE_VOLUME.get(chave)
    if guardada and guardada[0]() is img:
        return guardada[1]
    import numpy as np
    import SimpleITK as sitk
    h = hashlib.sha256()
    h.update(repr((tuple(img.GetSize()), tuple(round(float(v), 6) for v in
                                                img.GetSpacing()),
                   tuple(round(float(v), 4) for v in img.GetOrigin()),
                   tuple(round(float(v), 6) for v in img.GetDirection()),
                   img.GetPixelIDTypeAsString())).encode("utf-8"))
    # GUARDA: sem copia do volume -- a serie grande e onde a RAM aperta. A
    # vista e lida corte a corte, nos mesmos bytes que o `.tobytes()` daria.
    vista = sitk.GetArrayViewFromImage(img)
    if vista.flags.c_contiguous:
        h.update(memoryview(vista).cast("B"))
    else:
        for corte in vista:
            h.update(np.ascontiguousarray(corte).tobytes())
    del vista
    valor = h.hexdigest()
    _IMPRESSOES_DE_VOLUME.clear()
    try:
        # GUARDA: referencia fraca -- a imagem da serie nao fica viva no
        # vigia depois que a serie acaba.
        _IMPRESSOES_DE_VOLUME[chave] = (weakref.ref(img), valor)
    except TypeError:
        pass
    return valor


def _versao(dist):
    try:
        from importlib import metadata
        return metadata.version(dist)
    except Exception:
        return u"?"


def impressao_dos_pesos(task, recorte_no_corpo=True, dataset_base=None, body_ultra=False, com_data=True):
    partes = []
    try:
        import radai_tasks as _rt
        base = _rt.pasta_pesos()
        if dataset_base is None:
            nums = sorted(_rt.datasets_necessarios(task, recorte_no_corpo) or ())
        else:
            nums = [dataset_base] + ([_rt.DATASET_BODY] if recorte_no_corpo else [])
        if body_ultra:
            nums = [_rt.DATASET_BODY_ULTRA if n == _rt.DATASET_BODY else n for n in nums]
        nomes = sorted(os.listdir(base)) if base and os.path.isdir(base) else []
        for n in nums:
            pref = "Dataset%03d_" % int(n)
            achou = [d for d in nomes if d.startswith(pref)]
            for d in achou:
                tot, cont, mt = 0, 0, 0.0
                for raiz, _x, fs in os.walk(os.path.join(base, d)):
                    for f in fs:
                        try:
                            st = os.stat(os.path.join(raiz, f))
                        except OSError:
                            continue
                        tot += st.st_size
                        cont += 1
                        mt = max(mt, st.st_mtime)
                partes.append((d, cont, tot, int(mt)) if com_data else (d, cont, tot))
            if not achou:
                partes.append(("Dataset%03d" % int(n), 0, 0, 0))
    except Exception as e:
        partes.append(("?", type(e).__name__))
    return hashlib.sha256(repr(partes).encode("utf-8")).hexdigest()


def impressao_do_envelope(caminho):
    try:
        h = hashlib.sha256()
        with open(str(caminho), "rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                h.update(bloco)
        return h.hexdigest()[:16]
    except Exception:
        return u"sem envelope"


def da_estacao(envelope=None, codigo=None):
    """A parte da receita que muda com a versão do app e da biblioteca, igual em toda task."""
    from radai_ts_runner import modo_da_volta
    return {"versao_do_cache": VERSAO_DO_CACHE,
            "codigo_da_grade": codigo or u"?",
            "totalsegmentator": _versao("TotalSegmentator"),
            "nnunetv2": _versao("nnunetv2"),
            "envelope": impressao_do_envelope(envelope) if envelope
            else u"sem envelope",
            "volta": modo_da_volta() if envelope else "vizinho"}


def receita(task, recorte_no_corpo=False, caixa=None, envelope=None,
            codigo=None, dataset_base=None, body_ultra=False):
    rec = dict(da_estacao(envelope, codigo), task=task,
               pesos=impressao_dos_pesos(task, bool(recorte_no_corpo), dataset_base, body_ultra),
               body_seg=bool(recorte_no_corpo),
               clip_box=[list(p) for p in (caixa or {}).get("zyx") or ()])
    if (caixa or {}).get("sem_localizador"):
        rec["sem_localizador"] = True
    if (caixa or {}).get("rotulos_vigiados"):
        rec["rotulos_vigiados"] = list(caixa.get("rotulos_vigiados") or ())
    if (caixa or {}).get("rotulos_reserva"):
        rec["rotulos_reserva"] = list(caixa["rotulos_reserva"])
    if (caixa or {}).get("rotulo_unico"):
        rec["rotulo_unico"] = caixa["rotulo_unico"]
    if dataset_base is not None:
        rec["dataset_base"] = dataset_base
    if body_ultra:
        rec["body_dataset"] = 299
    return rec


def chave(impressao_volume, task, rec):
    base = json.dumps([impressao_volume, task, rec], sort_keys=True)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _livre_gb(p):
    try:
        return shutil.disk_usage(str(p)).free / 1e9
    except Exception:
        return None


def ler(ch, p=None):
    d = (Path(p) if p is not None else pasta()) / ch
    try:
        import numpy as np
        with open(str(d / ARQUIVO_DA_META), encoding="utf-8") as f:
            meta = json.load(f)
        with np.load(str(d / ARQUIVO_DOS_ROTULOS)) as z:
            arr = z["arr"]
        try:
            os.utime(str(d), None)
        except OSError:
            pass
        return arr, meta
    except Exception:
        return None


def serve(ch, estacao, p=None):
    """A máscara está guardada e saiu desta versão. A de outra versão não é encontrada por quem refaz só o acabamento."""
    try:
        with open(str((Path(p) if p is not None else pasta()) / str(ch) / ARQUIVO_DA_META), encoding="utf-8") as f:
            rec = json.load(f)["receita"]
        return all(rec.get(k) == v for k, v in estacao.items())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _renomear(de, para):
    # GUARDA: no Windows, leitor ou antivírus com o arquivo aberto nega a troca por um instante.
    for espera in (.05, .1, .2, .4, .8):
        try:
            return os.rename(de, para)
        except PermissionError:
            time.sleep(espera)
    return os.rename(de, para)


def trocar_pasta(nova, final):
    """Põe a pasta pronta no lugar da outra, que só sai depois."""
    velha = None
    if os.path.isdir(final):
        velha = "%s.velha_%d" % (final, os.getpid())
        shutil.rmtree(velha, ignore_errors=True)
        _renomear(final, velha)
    try:
        _renomear(nova, final)
    except OSError:
        if velha:
            _renomear(velha, final)
        raise
    if velha:
        shutil.rmtree(velha, ignore_errors=True)


def por_no_lugar(raiz, ch, arr, meta):
    """Escreve o mapa e a ficha numa pasta ao lado e só então a põe no lugar. Levanta quando não consegue."""
    import numpy as np
    tmp = os.path.join(str(raiz), u"_gravando_%s_%d" % (ch[:12], os.getpid()))
    shutil.rmtree(tmp, ignore_errors=True)
    os.mkdir(tmp)
    try:
        a = np.asarray(arr)
        if a.dtype != np.dtype(np.int16):
            from radai_geom import _campo
            convertido = _campo(a.shape, np.int16)
            np.copyto(convertido, a, casting="unsafe")
            a = convertido
        rotulos = os.path.join(tmp, ARQUIVO_DOS_ROTULOS)
        np.savez_compressed(rotulos, arr=a)
        m = dict(meta or {})
        m["gravado_em"] = time.strftime("%Y-%m-%d %H:%M:%S")
        m["bytes"] = int(os.path.getsize(rotulos))
        with open(os.path.join(tmp, ARQUIVO_DA_META), "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False)
        trocar_pasta(tmp, os.path.join(str(raiz), ch))
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def gravar(ch, arr, meta, p=None):
    raiz = Path(p) if p is not None else pasta()
    ok, motivo = conferir_pasta(raiz)
    if not ok:
        return False, motivo
    try:
        raiz.mkdir(parents=True, exist_ok=True)
        livre = _livre_gb(raiz)
        tam = float(getattr(arr, "nbytes", 0)) / 1e9
        if livre is not None and livre < tam + FOLGA_DO_DISCO_GB:
            return False, (u"o disco do cache tem %.1f GB livres: nao gravo"
                           % livre)
        por_no_lugar(raiz, ch, arr, meta)
        return True, u""
    except Exception as e:
        return False, u"nao gravei no cache (%s: %s)" % (type(e).__name__,
                                                         str(e)[:120])


def _entradas(raiz):
    fora = []
    try:
        for nome in os.listdir(str(raiz)):
            d = os.path.join(str(raiz), nome)
            if not os.path.isdir(d):
                continue
            tam = 0
            for f in os.listdir(d):
                try:
                    tam += os.path.getsize(os.path.join(d, f))
                except OSError:
                    pass
            try:
                quando = os.path.getmtime(d)
            except OSError:
                quando = 0.0
            fora.append((quando, tam, d))
    except OSError:
        return []
    return sorted(fora)


def faxina(ttl_dias=TTL_DIAS, teto_gb=TETO_GB, agora=None, p=None):
    raiz = Path(p) if p is not None else pasta()
    agora = time.time() if agora is None else float(agora)
    apagadas = 0
    ents = _entradas(raiz)
    vivas = []
    for quando, tam, d in ents:
        if (agora - quando > ttl_dias * 86400.0
                or os.path.basename(d).startswith("_gravando_")
                and agora - quando > 3600.0):
            shutil.rmtree(d, ignore_errors=True)
            apagadas += 1
        else:
            vivas.append((quando, tam, d))
    total = sum(t for _q, t, _d in vivas)
    teto = float(teto_gb) * 1e9
    for quando, tam, d in list(vivas):
        if total <= teto:
            break
        shutil.rmtree(d, ignore_errors=True)
        apagadas += 1
        total -= tam
        vivas.remove((quando, tam, d))
    return {"apagadas": apagadas, "ocupado_gb": round(total / 1e9, 2),
            "entradas": len(vivas)}


def estado(p=None):
    raiz = Path(p) if p is not None else pasta()
    ok, motivo = conferir_pasta(raiz)
    ents = _entradas(raiz) if ok else []
    return {"pasta": str(raiz), "ligado": ok, "motivo": motivo,
            "entradas": len(ents),
            "ocupado_gb": round(sum(t for _q, t, _d in ents) / 1e9, 2),
            "ttl_dias": TTL_DIAS, "teto_gb": TETO_GB}


_MOTORES = ContextVar("cache_motores_serie", default=None)


def por_serie(fn):
    @wraps(fn)
    def processar(s, *args, **kwargs):
        estado = {"apenas_pos": bool(s.get("so_pos")), "esperados": s.get("so_pos_motores") or {},
                  "usados": {}, "ref": None}
        token = _MOTORES.set(estado)
        try:
            return fn(s, *args, **kwargs)
        finally:
            _MOTORES.reset(token)
    return processar


def volume_dos_motores(ref):
    estado = _MOTORES.get()
    if estado is not None:
        estado["ref"] = ref


def participacoes_v9():
    estado = _MOTORES.get()
    return sorted(estado.get("fontes_v9", ())) if estado else []


def registrar_fonte_v9(nome):
    estado = _MOTORES.get()
    if estado is not None:
        estado.setdefault("fontes_v9",set()).add(nome)


def motores_usados():
    estado = _MOTORES.get()
    return dict(estado["usados"]) if estado else {}


def conferir_refeito(motores):
    estado = _MOTORES.get()
    if estado and estado["apenas_pos"]:


        # GUARDA: recibo antigo de AUTO traz a CADS 556, que o AUTO não roda mais; ela não pode recusar o refazer.
        finais = {"prv_da", "moose_ribs", "jhu_rectum", "moose_lv", "moose_lv_campo_amplo", "cads_556_prostate"}
        esperados = {k:v for k,v in estado["esperados"].items() if k not in finais}
        usados = {k:v for k,v in estado["usados"].items() if k not in finais}
        motores = set(motores) - finais
        if set(motores) != set(esperados) or usados != esperados:
            raise RuntimeError("O cache de motores não reproduziu todas as estruturas da entrega anterior.")


@lru_cache(maxsize=96)
def _sha_de_peso(path, tamanho, alterado, criado):
    h = hashlib.sha256()
    with open(path, "rb") as entrada:
        for bloco in iter(lambda: entrada.read(1024 * 1024), b""):
            h.update(bloco)
    atual = Path(path).stat()
    if (atual.st_size, atual.st_mtime_ns, atual.st_ctime_ns) != (tamanho, alterado, criado):
        raise OSError("O arquivo de pesos mudou durante a leitura.")
    return h.hexdigest()


def _receita_motor(caixa, forma, device, versao, pesos, assinaturas_anteriores=None):
    impressoes = []
    for peso in pesos:
        assinatura = (assinaturas_anteriores or {}).get(Path(peso).name)
        if assinatura is None:
            st = Path(peso).stat()
            assinatura = _sha_de_peso(str(peso), st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        impressoes.append(assinatura)
    return {"formato": 1, "caixa": tuple(map(int, caixa)), "forma": tuple(map(int, forma)),
            "pesos": impressoes, "motor": versao, "device": str(device),
            "bibliotecas": [_versao("torch"), _versao("nnunetv2"),
                             _versao("scipy"), _versao("SimpleITK")]}


def _chave_motor(motor, ref, caixa, forma, device, versao, pesos, assinaturas_anteriores=None):
    return chave(impressao_do_volume(ref), motor,
                 _receita_motor(caixa, forma, device, versao, pesos, assinaturas_anteriores))


def _hash_mapa(a):
    import numpy as np
    h = hashlib.sha256()
    for corte in a:
        h.update(memoryview(np.ascontiguousarray(corte)).cast("B"))
    return h.hexdigest()


def caminho_motor_valido(ch):
    if not isinstance(ch, str) or len(ch) != 64 or any(c not in "0123456789abcdef" for c in ch):
        return False
    d = pasta() / ch
    return (d / ARQUIVO_DOS_ROTULOS).is_file() and (d / ARQUIVO_DA_META).is_file()


def _mapa_do_motor(salvo, motor, forma):
    import numpy as np
    mapa, meta = salvo
    return (meta.get("motor") == motor and mapa.dtype == np.int16
            and mapa.shape == tuple(forma) and meta.get("dtype") in ("uint8", "int8", "int16")
            and _hash_mapa(mapa) == meta.get("sha256"))


def _aproveitar(salvo, dados):
    mapa, meta = salvo
    if dados is not None:
        dados.update(meta.get("dados") or {})
        dados["do_cache"] = True
    return mapa.astype(meta["dtype"], copy=False)


class ReprocessamentoSemMapa(RuntimeError):
    """O pedido de só acabamento deve conservar a entrega anterior."""


def rotulos_de_motor(motor, caixa, forma, device, versao, pesos, executar, dados=None, assinaturas_anteriores=None):
    """Guarda o mapa bruto na grade do modelo, antes de recompor o volume e seus metadados."""
    import numpy as np
    estado = _MOTORES.get()
    if not estado:
        return executar()
    apenas = estado["apenas_pos"]
    ch = None
    if apenas:
        esperado = estado["esperados"].get(motor)
        if caminho_motor_valido(esperado):
            try:
                meta_original = json.loads((pasta() / esperado / ARQUIVO_DA_META).read_text(encoding="utf-8"))
                device = meta_original.get("device") or device
            except (OSError, ValueError):
                pass
    candidatas = []
    import radai_guarda
    na_serie = None
    if not apenas and estado["ref"] is not None and radai_guarda.serie_em_curso():
        try:
            na_serie = (impressao_do_volume(estado["ref"]), motor,
                        _receita_motor(caixa, forma, device, versao, pesos()))
        except (OSError, ValueError, TypeError):
            pass
    if armado() and estado["ref"] is not None:
        try:
            arquivos = pesos()
            ch = _chave_motor(motor, estado["ref"], caixa, forma, device, versao, arquivos)
            candidatas.append(ch)
            if assinaturas_anteriores:
                anterior = _chave_motor(motor, estado["ref"], caixa, forma, device, versao,
                                        arquivos, assinaturas_anteriores)
                if anterior != ch:
                    candidatas.append(anterior)
        except (OSError, ValueError, TypeError):
            pass
    for candidata in candidatas:
        if apenas and estado["esperados"].get(motor) != candidata:
            continue
        salvo = ler(candidata)
        if salvo and salvo[1].get("chave") == candidata and _mapa_do_motor(salvo, motor, forma):
            estado["usados"][motor] = candidata
            return _aproveitar(salvo, dados)
    if apenas:
        raise ReprocessamentoSemMapa("Sem mapa compatível de %s para esta TC, recorte e pesos. Refaça a série inteira." % motor)
    salvo = radai_guarda.ler_mapa(*na_serie) if na_serie else None
    if salvo and _mapa_do_motor(salvo, motor, forma):
        if ch:
            # GUARDA: o refazer só do acabamento lê o cache da estação; sem esta cópia ele recusaria a série.
            if gravar(ch, salvo[0], dict(salvo[1], chave=ch, device=str(device)))[0]:
                estado["usados"][motor] = ch
        return _aproveitar(salvo, dados)
    mapa = executar()
    if ((ch or na_serie) and mapa.shape == tuple(forma) and str(mapa.dtype) in ("uint8", "int8", "int16")):

        h = hashlib.sha256()
        for corte in mapa:
            h.update(memoryview(np.ascontiguousarray(corte, dtype=np.int16)).cast("B"))
        registro = {"chave": ch, "motor": motor, "device": str(device), "dtype": str(mapa.dtype), "sha256": h.hexdigest()}
        if dados is not None:
            registro["dados"] = dict(dados)
        if na_serie:
            radai_guarda.gravar_mapa(*na_serie, mapa, registro)
        if ch and gravar(ch, mapa, registro)[0]:
            estado["usados"][motor] = ch
    return mapa
