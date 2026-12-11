"""Identidade dos recursos instalados, independente das atualizações de código."""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "local-suite/resource-package/1"
VERSION = r"[0-9]+(?:\.[0-9]+){1,3}"


def ler(raiz):
    raiz = Path(raiz)
    try:
        with (raiz / "bundle-origem.json").open(encoding="utf-8-sig") as stream:
            origem = json.load(stream)
        if not isinstance(origem, dict) or origem.get("source") == "pending":
            return {}
    except FileNotFoundError:
        origem = {}
    except (ValueError, OSError):
        return {}
    try:
        with (raiz / "pacote.json").open(encoding="utf-8-sig") as stream:
            data = json.load(stream)
        if data.get("schema") == SCHEMA and data.get("component") == "principal" and re.fullmatch(VERSION, data.get("version", "")):
            return data
        return {}
    except FileNotFoundError:
        pass
    except (ValueError, OSError, AttributeError, TypeError):
        return {}
    if origem:
        if origem.get("schema") != "local-suite/installed-bundle/1" or origem.get("product") != "principal":
            return {}
        version = origem.get("version")
        if origem.get("source") in ("offline", None) and isinstance(version, str) and re.fullmatch(VERSION, version):
            return {"component": "principal", "version": version, "source": "bundle-origem.json"}
        if origem.get("source") != "online" or version is not None:
            return {}
    try:
        with (raiz / "MANIFESTO.txt").open(encoding="utf-8-sig", errors="replace") as stream:
            for line in stream.read(16384).splitlines():
                match = re.fullmatch(r"\s*Vers[aã]o[\s.]*:\s*(" + VERSION + r")\s*", line, re.I)
                if match:
                    return {"component": "principal", "version": match[1], "source": "MANIFESTO.txt"}
    except OSError:
        pass
    return {}


def gravar(raiz, versao, requisitos):
    if not re.fullmatch(VERSION, versao) or not re.fullmatch(r"[a-f0-9]{64}", requisitos["impressao"]):
        raise ValueError("Versão ou impressão dos recursos inválida")
    destino = Path(raiz) / "pacote.json"
    dados = dict(schema=SCHEMA, component="principal", version=versao,
                 built_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 recipe_sha256=requisitos["impressao"], models=requisitos["modelos"])
    with tempfile.NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf-8") as temp:
        parcial = Path(temp.name)
        try:
            json.dump(dados, temp, ensure_ascii=False, sort_keys=True)
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            temp.close()
            parcial.unlink(missing_ok=True)
            raise
    try:
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
