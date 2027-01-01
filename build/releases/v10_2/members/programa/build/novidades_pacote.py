"""Monta o pacote de novidades: a página da versão nova, com as imagens, para o app mostrar antes de atualizar.

    python build/novidades_pacote.py 10.2 PASTA            grava PASTA/LOCAL_SUITE_NOVIDADES.json
    python build/novidades_pacote.py 10.2 RAIZ --espelho   grava em RAIZ/v10.2 e anuncia no RAIZ/latest.json

Lê app/data/novidades.json e app/data/novidades/. Recusa a página em que falte imagem ou língua, ou que passe do limite.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
import radai_version as V

TETO_DO_MANIFESTO_BYTES = 4096


def montar(versao, dados=RAIZ / "app/data"):
    dados = Path(dados)
    versoes = json.loads((dados / "novidades.json").read_text(encoding="utf-8"))["versoes"]
    pagina = next((v for v in versoes if v["versao"] == versao), None)
    if pagina is None:
        raise ValueError("novidades.json não tem a página da versão %s." % versao)
    for item in pagina["itens"]:
        if item.get("imagem"):
            arquivo = dados / "novidades" / item["imagem"]
            if not arquivo.is_file():
                raise ValueError("%s: falta a imagem %s." % (item["id"], item["imagem"]))
            item["imagem"] = base64.b64encode(arquivo.read_bytes()).decode("ascii")
    corpo = json.dumps(dict(pagina, esquema=V.ESQUEMA_DO_PACOTE), ensure_ascii=False,
                       separators=(",", ":")).encode("utf-8")
    V.pagina_do_pacote(corpo, versao)
    if len(corpo) > V.TETO_DO_PACOTE_BYTES:
        raise ValueError("O pacote tem %d bytes, e o app aceita até %d." % (len(corpo), V.TETO_DO_PACOTE_BYTES))
    return corpo


def anunciar(raiz, versao, corpo):
    """Grava o pacote na pasta da versão do espelho e o declara no latest.json, sem mudar os outros campos."""
    raiz = Path(raiz)
    manifesto = json.loads((raiz / "latest.json").read_bytes())
    if manifesto["version"] != versao:
        raise ValueError("O latest.json anuncia a %s, e o pacote é da %s." % (manifesto["version"], versao))
    manifesto["news"] = {"size": len(corpo), "sha256": hashlib.sha256(corpo).hexdigest()}
    texto = json.dumps(manifesto, separators=(",", ":")) + "\n"
    if len(texto) > TETO_DO_MANIFESTO_BYTES:
        raise ValueError("O latest.json passaria de %d bytes, e os apps já instalados o recusariam."
                         % TETO_DO_MANIFESTO_BYTES)
    arquivo = raiz / ("v" + versao) / V.NOME_DO_PACOTE
    arquivo.write_bytes(corpo)
    (raiz / "latest.json").write_text(texto, encoding="ascii", newline="\n")
    return arquivo


def main():
    ap = argparse.ArgumentParser(description="Monta o pacote de novidades de uma versão.")
    ap.add_argument("versao")
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--espelho", action="store_true",
                    help="A pasta é a raiz do espelho, que já tem o latest.json e a pasta da versão.")
    args = ap.parse_args()
    corpo = montar(args.versao)
    if args.espelho:
        arquivo = anunciar(args.pasta, args.versao, corpo)
    else:
        arquivo = args.pasta / V.NOME_DO_PACOTE
        arquivo.write_bytes(corpo)
    print("%s\n%d bytes\nSHA-256 %s" % (arquivo, len(corpo), hashlib.sha256(corpo).hexdigest()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
