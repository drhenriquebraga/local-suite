"""Monta o patch adicional desta máquina: reaproveita os pacotes que já existem e prepara só o que faltar."""
import argparse
import os
from pathlib import Path
import sys
import zipfile

AQUI = Path(__file__).resolve().parent
PREPARO = ".patch-adicional"
sys.path[:0] = [str(AQUI), str(AQUI.parents[0] / "app")]
import radai_patch_adicional as patch


def pastas(saida, origem=None):
    lista = [origem, saida, Path(saida) / PREPARO, Path(os.environ.get("SystemDrive", "C:") + "/") / "AI_BUNDLES", Path.home() / "Downloads"]
    lista += [Path(p) for p in os.environ.get("LOCAL_SUITE_BUNDLE_CACHE", "").split(os.pathsep) if p]
    return [p for p in dict.fromkeys(Path(p) for p in lista if p) if p.is_dir()]


def _versoes():
    import json
    import radai_pelve_patch as pelve
    dados = json.loads((AQUI.parents[0] / "packager" / "plugin-options.json").read_text(encoding="utf-8-sig"))["plugins"]
    return {"neuro-rt": "NEURO_RT_OFFLINE_v%s.zip" % dados["neuro-rt"]["code_version"], "pelve-c19": pelve.NOME}


def achar(saida, origem=None):
    """Pacotes já prontos, na versão atual. Versão antiga não serve: o app recusaria na instalação."""
    prontos = {}
    for item, nome in _versoes().items():
        for pasta in pastas(saida, origem):
            f = pasta / nome
            try:
                if f.is_file() and patch.identificar(f) == item:
                    prontos[item] = f
                    break
            except (OSError, ValueError, zipfile.BadZipFile):
                continue
    return prontos


def montar(saida, origem=None, rede=False, estacao=None, log=print):
    saida = Path(saida).resolve()
    saida.mkdir(parents=True, exist_ok=True)
    pacotes = achar(saida, origem)
    for item, f in pacotes.items():
        log("%s: aproveitando %s" % (patch.TITULOS[item], f))
    faltam = [i for i in patch.ITENS if i not in pacotes]
    if faltam and not rede:
        raise patch.PatchInvalido("Falta preparar: %s. Aponte a pasta onde estão os pacotes ou permita baixar." % ", ".join(patch.TITULOS[i] for i in faltam))
    # GUARDA: o que já foi preparado fica nesta pasta até o ZIP final existir; repetir com a mesma saída retoma daqui.
    preparo = saida / PREPARO
    for item in faltam:
        log("%s: preparando" % patch.TITULOS[item])
        preparo.mkdir(exist_ok=True)
        if item == "pelve-c19":
            import radai_pelve_patch as pelve
            pacotes[item] = pelve.montar(preparo, origem, rede=True, log=log)
        else:
            import pacotes_portateis
            pacotes[item] = pacotes_portateis.preparar([item], preparo, estacao)[0]
    final = patch.juntar(pacotes, saida, log)
    for f in pacotes.values():
        if Path(f).parent == preparo:
            Path(f).unlink()
    if preparo.is_dir() and not any(preparo.iterdir()):
        preparo.rmdir()
    return final


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--saida", type=Path, required=True)
    p.add_argument("--origem", type=Path)
    p.add_argument("--rede", action="store_true")
    p.add_argument("--reutilizar-instalacao", type=Path)
    a = p.parse_args()
    try:
        print(montar(a.saida, a.origem, a.rede, a.reutilizar_instalacao))
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(str(e))
        raise SystemExit(2)
