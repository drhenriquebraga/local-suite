"""Verifica os recursos obrigatórios da estação antes de aceitar um bundle portátil."""
import hashlib
import json
import os
from pathlib import Path
import sys


def obrigatorios(completo):
    return ["moose_ribs", "jhu_rectum", "cads_558", "cubero_hn"] if completo else ["moose_ribs"]


def validar(raiz):
    sys.path.insert(0, str(raiz))
    import radai_models

    os.environ["RADAI_MODELOS_DIR"] = str(raiz / "modelos")
    perfil = raiz / "suite-profile.json"
    dados = json.loads(perfil.read_text(encoding="utf-8-sig")) if perfil.exists() else {}
    for ident in obrigatorios(dados.get("profile", "full") != "lung-rt"):
        m = radai_models.MODELOS[ident]
        estado = radai_models.estado_do_modelo(ident)
        if not estado["instalado"]:
            raise ValueError(f"{ident}: missing {', '.join(estado['faltando'])}")
        pasta = Path(estado["pasta"])
        for nome, _ in m.get("conteudo") or m["arquivos"]:
            sha = hashlib.sha256()
            with (pasta / nome).open("rb") as f:
                for bloco in iter(lambda: f.read(4 << 20), b""):
                    sha.update(bloco)
            if sha.hexdigest() not in radai_models._somas_aceitas(m, nome, m["sha256"][nome]):
                raise ValueError(f"{ident}: integrity failure in {nome}")


if __name__ == "__main__":
    validar(Path(sys.argv[1]).resolve())
