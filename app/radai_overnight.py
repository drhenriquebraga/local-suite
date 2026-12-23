# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import time

PASTA_DE_PRESENCA = ".radai-status"
SEM_SINAL_MIN = 20.0
CONFIRMAR_APOS_H = 24.0
NOME_REGISTRO_ANTIGO = "_overnight_servicos.json"


def apagar_registro_antigo(log=None, pasta=""):
    base = str(pasta or "").strip() or os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(base, NOME_REGISTRO_ANTIGO)
    if not os.path.isfile(p):
        return False
    pausados = []
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        pausados = [str(s.get("nome") or "")[:40]
                    for s in (d.get("servicos") or [])
                    if isinstance(s, dict) and s.get("acao") == "parado"]
    except Exception:
        pass
    try:
        os.remove(p)
    except Exception:
        return False
    if log:
        try:
            log(u"apagado o registro de um turno antigo que pausava servicos%s; "
                u"esta versao nao pausa servico nenhum, e o que ficou parado "
                u"volta no proximo arranque do Windows"
                % ((u" (%s)" % ", ".join(pausados)) if pausados else u""))
        except Exception:
            pass
    return True


def frota(status_dir, eu="", parado_min=SEM_SINAL_MIN):
    fora = []
    base = str(status_dir or "").strip().strip('"')
    if not base:
        return fora
    eu = str(eu or "").strip().upper()
    try:
        nomes = sorted(os.listdir(base))
    except Exception:
        return fora
    agora = time.time()
    for n in nomes:
        if not n.lower().endswith(".json"):
            continue
        cam = os.path.join(base, n)
        try:
            muda = max(0.0, (agora - os.path.getmtime(cam)) / 60.0)
        except OSError:
            muda = 0.0
        try:
            with open(cam, "r", encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                continue
        except Exception:
            fora.append({"maquina": n[:-5], "arquivo": cam, "legivel": False, "muda_min": muda,
                         "turno_desde": 0.0, "atual": None, "concluidas": 0, "na_fila": 0,
                         "parada": True, "eu": (n[:-5].upper() == eu)})
            continue
        maq = str(d.get("maquina") or n[:-5])
        try:
            desde = float(d.get("turno_desde") or 0)
        except (TypeError, ValueError):
            desde = 0.0
        fora.append({
            "maquina": maq, "arquivo": cam, "legivel": True, "muda_min": muda,
            "turno_desde": desde,
            "atual": d.get("atual"), "quando": d.get("quando") or "",
            "concluidas": int(d.get("concluidas_sessao") or 0),
            "na_fila": int(d.get("na_fila") or 0),
            "adiadas": int(d.get("adiadas") or 0),
            "pausado": bool(d.get("pausado")),
            "versao": str(d.get("versao") or ""),
            "erro": str(d.get("worker_erro") or "")[:200],
            "parada": muda > float(parado_min),
            "eu": (maq.upper() == eu),
        })
    return fora


def consultar_frota(pedido):
    if "raizes" in pedido:
        import radai_archive
        pastas = [os.path.join(p, PASTA_DE_PRESENCA) for p in pedido["raizes"]
                  if not radai_archive.em_pasta_sincronizada(p)[0]]
    else:
        pastas = [pedido["pasta"]]
    por_estacao = {}
    for pasta in dict.fromkeys(pastas):
        for dados in frota(pasta, eu=pedido["maquina"]):
            nome = dados.get("maquina")
            anterior = por_estacao.get(nome)
            if nome and (anterior is None or (dados["legivel"], -dados["muda_min"]) >
                         (anterior["legivel"], -anterior["muda_min"])):
                por_estacao[nome] = dados
    maquinas = list(por_estacao.values())
    return {"ok": True, "configurado": bool(pastas), "maquinas": maquinas,
            "resumo": resumo_da_frota(maquinas), "aviso": ""}


def _presencas(raizes, eu, agora):
    """As outras estações com o turno aberto em cada raiz ou numa pasta acima dela."""
    import radai_archive
    for raiz in raizes:
        if radai_archive.em_pasta_sincronizada(raiz)[0]:
            continue
        pasta = os.path.abspath(raiz)
        while True:
            for m in frota(os.path.join(pasta, PASTA_DE_PRESENCA), eu=eu):
                if m["eu"]:
                    continue
                aberto_h = (agora - m["turno_desde"]) / 3600.0 if m["turno_desde"] else 0.0
                m["raiz"] = raiz
                m["confirmar"] = (m["muda_min"] > SEM_SINAL_MIN
                                  and max(aberto_h, m["muda_min"] / 60.0) > CONFIRMAR_APOS_H)
                yield m
            acima = os.path.dirname(pasta)
            if acima == pasta:
                break
            pasta = acima


def estacoes_na_pasta(pedido):
    import radai_archive
    raizes, eu = pedido["raizes"], pedido["maquina"]
    por_nome = {}
    for m in _presencas(raizes, eu, time.time()):
        chave = m["maquina"].upper()
        if chave not in por_nome or m["muda_min"] < por_nome[chave]["muda_min"]:
            por_nome[chave] = m
    return {"ok": True,
            "estacoes": [{k: m[k] for k in ("maquina", "raiz", "turno_desde", "muda_min", "parada", "confirmar")}
                         for _, m in sorted(por_nome.items())],
            "nuvem": [r for r in raizes if radai_archive.em_pasta_sincronizada(r)[0]],
            "sem_acesso": [r for r in raizes if not os.path.isdir(r)]}


def limpar_estacoes(pedido):
    """Apaga só a presença que, relida agora, continua velha e sem sinal."""
    nomes = {str(n).upper() for n in pedido["estacoes"]}
    limpas = set()
    for m in _presencas(pedido["raizes"], pedido["maquina"], time.time()):
        if m["confirmar"] and m["maquina"].upper() in nomes and retirar_presencas([m["arquivo"]]):
            limpas.add(m["maquina"])
    return dict(estacoes_na_pasta(pedido), limpas=sorted(limpas))


def retirar_presencas(arquivos):
    fora = []
    for arquivo in arquivos:
        pasta, nome = os.path.split(arquivo)
        if os.path.basename(pasta) != PASTA_DE_PRESENCA or not nome.lower().endswith(".json"):
            continue
        try:
            os.remove(arquivo)
        except FileNotFoundError:
            # GUARDA: servidor fora do ar também chega aqui; sem a raiz à vista, o arquivo continua por apagar.
            if not os.path.isdir(os.path.dirname(pasta)):
                continue
        except OSError:
            continue
        fora.append(arquivo)
        try:
            os.rmdir(pasta)
        except OSError:
            pass
    return fora


def retirar_em_processo(arquivos, prazo):
    """Apaga num filho descartável: um servidor que não responde não prende o encerramento."""
    try:
        filho = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return []
    try:
        saida, _ = filho.communicate(json.dumps(list(arquivos)).encode("utf-8"), timeout=prazo)
        return json.loads(saida) if filho.returncode == 0 else []
    except ValueError:
        return []
    except subprocess.TimeoutExpired:
        filho.kill()
        try:
            filho.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            pass
        return []


def resumo_da_frota(maquinas):
    n = len(maquinas or ())
    paradas = len([m for m in (maquinas or ()) if m.get("parada")])
    trabalhando = len([m for m in (maquinas or ())
                       if not m.get("parada") and m.get("atual")])
    concluidas = sum(int(m.get("concluidas") or 0) for m in (maquinas or ()))
    adiadas = sum(int(m.get("adiadas") or 0) for m in (maquinas or ()))
    return {"n": n, "trabalhando": trabalhando, "paradas": paradas,
            "concluidas": concluidas, "adiadas": adiadas}


if __name__ == "__main__":
    sys.stdout.write(json.dumps(retirar_presencas(json.load(sys.stdin.buffer))))
