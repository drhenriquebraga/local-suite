# -*- coding: utf-8 -*-
"""Índice dos estudos anatômicos da estação: estudos.jsonl, ao lado do índice do acervo e com a mesma trava."""
import json
import os
from datetime import datetime

import radai_archive

MODALIDADES = ("CT", "MR")
ULTIMAS = 5


def caminho(criar=False):
    raiz = radai_archive.raiz()
    if criar:
        raiz.mkdir(parents=True, exist_ok=True)
    return raiz / "estudos.jsonl"


def registrar(uid, pasta, conjunto, pid="", date="", modalidade="", regioes=(), modos=(), estruturas=0, cortes=0, secs=0):
    """Acrescenta um estudo gravado. Devolve False quando o índice não aceita; o estudo em si não depende disso."""
    reg = dict(uid=str(uid), pasta=str(pasta), pid=str(pid or ""), date=str(date or ""),
               quando=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), modalidade=str(modalidade or "").upper(),
               regioes=sorted(map(str, regioes)), modos=[str(m) for m in modos], estruturas=int(estruturas),
               cortes=int(cortes), conjunto=str(conjunto), secs=int(secs or 0))
    linha = json.dumps(reg, ensure_ascii=False).encode("utf-8") + b"\n"
    try:
        alvo = caminho(criar=True)
        with radai_archive._travar_indice(alvo), open(alvo, "a+b") as f:
            # GUARDA: linha cortada por queda não pode engolir a seguinte.
            if f.seek(0, os.SEEK_END):
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    linha = b"\n" + linha
            f.write(linha)
        return True
    except OSError:
        return False


def _certo(reg):
    return (isinstance(reg, dict) and all(isinstance(reg.get(k), str) for k in ("uid", "pasta", "modalidade")) and reg["uid"] and reg["pasta"]
            and isinstance(reg.get("secs"), int) and isinstance(reg.get("regioes"), list) and all(isinstance(r, str) for r in reg["regioes"]))


def _linhas(parar=None):
    try:
        with open(caminho(), "rb") as f:
            for linha in radai_archive._linhas_recentes(f, parar):
                try:
                    reg = json.loads(linha)
                except (ValueError, RecursionError):
                    continue
                if _certo(reg):
                    yield reg
    except OSError:
        return


def listar(limite=None, parar=None):
    """O último registro de cada estudo, do mais novo para o mais velho. Pasta fora do ar continua na lista."""
    vistos, fora = set(), []
    for reg in _linhas(parar):
        quem = reg["uid"], os.path.normcase(os.path.abspath(reg["pasta"]))
        if quem in vistos:
            continue
        vistos.add(quem)
        fora.append(reg)
        if limite and len(fora) >= limite:
            break
    return fora


def tempos():
    """Segundos medidos nesta estação, por modalidade e regiões: a mediana das últimas execuções, a mais recente antes."""
    grupos = {}
    for reg in _linhas():
        if reg["secs"] and reg["modalidade"] in MODALIDADES:
            grupos.setdefault((reg["modalidade"], tuple(reg["regioes"])), []).append(reg["secs"])
    return [dict(modalidade=m, regioes=list(r), secs=sorted(s[:ULTIMAS])[len(s[:ULTIMAS]) // 2], vezes=len(s))
            for (m, r), s in grupos.items()]


def tempo_medido(modalidade, regioes):
    """Segundos desta estação para o mesmo conjunto de regiões, ou None quando ela ainda não mediu."""
    alvo = str(modalidade or "").upper(), sorted(map(str, regioes))
    return next((t["secs"] for t in tempos() if (t["modalidade"], t["regioes"]) == alvo), None)
