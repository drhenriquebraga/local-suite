"""Baixa, online, os acervos de TC de uso livre listados em forge_fontes.json, e registra cada um para o índice.

Só roda com internet: as fontes não entram no instalador. Numa estação sem internet, o acervo chega pelo bundle
offline (Forge-Offline.ps1), montado numa estação que baixou.

- Fontes do tipo zenodo: baixa os arquivos do registro, retoma download interrompido, confere o MD5 do Zenodo,
  extrai (com extrair_so, só os membros que casam com os padrões), registra em <dados>/acervo/acervos.json e reindexa.
- Fontes do tipo manual: não baixa; a pessoa baixa no navegador e importa a pasta.
- O progresso vai para <dados>/acervo/download.json, que a tela lê.

Uso: python forge_baixar.py --dados <raiz de dados> [--fontes id ...] [--destino pasta] [--simular]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import fnmatch
import hashlib
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
SEM_REDE = ("Sem acesso ao repositório. Rode a partir de um computador com Internet e livre acesso aos repositórios; "
            "numa estação offline, o acervo chega pelo bundle offline.")
AGENTE = "TheForge/1.0 (download de acervo publico)"


def ler_json(p, padrao=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else padrao


def gravar_json(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def pedir(url, inicio=0, tempo=60):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, **({"Range": f"bytes={inicio}-"} if inicio else {})})
    return urllib.request.urlopen(req, timeout=tempo)


def arquivos_zenodo(registro):
    try:
        with pedir(f"https://zenodo.org/api/records/{registro}", tempo=30) as r:
            d = json.load(r)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SystemExit(f"{SEM_REDE} ({type(e).__name__})")
    return [dict(nome=f["key"], tamanho=int(f["size"]), md5=f["checksum"].split(":", 1)[-1],
                 url=f["links"]["self"]) for f in d["files"]]


class Progresso:
    def __init__(self, arquivo, fontes):
        self.arquivo = arquivo
        self.d = dict(inicio=datetime.now().isoformat(timespec="seconds"), fim=None, erro=None,
                      fontes={f: dict(estado="na fila") for f in fontes})
        self.ultimo = 0.0
        self.gravar(forcar=True)

    def fonte(self, fid, forcar=True, **campos):
        self.d["fontes"][fid].update(campos)
        self.gravar(forcar)

    def gravar(self, forcar=False):
        if forcar or time.time() - self.ultimo > 2:
            gravar_json(self.arquivo, self.d)
            self.ultimo = time.time()


def baixar_arquivo(arq, pasta, prog, fid, ja, total):
    """Baixa com retomada. Devolve o caminho final depois de conferir o MD5."""
    final = pasta / arq["nome"]
    if final.is_file() and final.stat().st_size == arq["tamanho"]:
        return final
    parcial = pasta / (arq["nome"] + ".parcial")
    inicio = parcial.stat().st_size if parcial.is_file() else 0
    for tentativa in range(5):
        try:
            with pedir(arq["url"], inicio) as r, open(parcial, "ab" if inicio else "wb") as f:
                if inicio and r.status != 206:
                    f.seek(0)
                    f.truncate()
                    inicio = 0
                while True:
                    bloco = r.read(1 << 20)
                    if not bloco:
                        break
                    f.write(bloco)
                    inicio += len(bloco)
                    prog.fonte(fid, forcar=False, estado="baixando", arquivo=arq["nome"], baixado=ja + inicio, total=total)
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            prog.fonte(fid, estado="reconectando", aviso=f"{type(e).__name__}, tentativa {tentativa + 2} de 5")
            time.sleep(5 * (tentativa + 1))
            inicio = parcial.stat().st_size if parcial.is_file() else 0
    else:
        raise RuntimeError(SEM_REDE)
    prog.fonte(fid, estado="conferindo MD5", arquivo=arq["nome"])
    h = hashlib.md5()
    with open(parcial, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 22), b""):
            h.update(bloco)
    if h.hexdigest() != arq["md5"]:
        parcial.unlink()
        raise RuntimeError(f"{arq['nome']}: MD5 não confere com o Zenodo; o arquivo foi descartado.")
    parcial.replace(final)
    return final


def _quer(nome, padroes):
    return not padroes or any(fnmatch.fnmatch(nome, p) or fnmatch.fnmatch(nome, p + "/*") for p in padroes)


def extrair(zip_path, destino, so=None):
    """Extrai sem deixar entrada sair da pasta (nome absoluto ou com ..). Com so, só os membros que casam."""
    raiz = destino.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            alvo = (destino / info.filename).resolve()
            if raiz != alvo and raiz not in alvo.parents:
                raise RuntimeError(f"{zip_path.name}: entrada fora da pasta, extração recusada.")
        z.extractall(destino, [i for i in z.infolist() if _quer(i.filename, so)])


def registrar(dados, fonte, raiz):
    arq = Path(dados) / "acervo" / "acervos.json"
    reg = ler_json(arq, {"acervos": []})
    campos = ("nome", "formato", "tc", "pasta_caso", "licenca", "atribuicao", "fonte", "segmentacao")
    novo = dict(id=fonte["id"], raiz=str(raiz), origem="baixado pela The Forge",
                baixado_em=datetime.now().isoformat(timespec="seconds"), **{k: fonte[k] for k in campos if k in fonte})
    reg["acervos"] = [a for a in reg["acervos"] if a["id"] != fonte["id"]] + [novo]
    gravar_json(arq, reg)


def main(a):
    todas = ler_json(a.fontes_json)["fontes"]
    escolhidas = [f for f in todas if f["tipo"] == "zenodo" and (not a.fontes or f["id"] in a.fontes)]
    manuais = [f["id"] for f in todas if f["tipo"] == "manual" and (not a.fontes or f["id"] in a.fontes)]
    if manuais:
        print("Manual, sem download automático:", ", ".join(manuais))
    destino = Path(a.destino) if a.destino else Path(a.dados) / "acervo" / "imagens"
    plano = []
    for f in escolhidas:
        arqs = arquivos_zenodo(f["registro"])
        plano.append((f, arqs, sum(x["tamanho"] for x in arqs)))
    total = sum(t for _, _, t in plano)
    destino.mkdir(parents=True, exist_ok=True)
    livre = shutil.disk_usage(destino).free
    for f, arqs, t in plano:
        print(f"{f['id']}: {len(arqs)} arquivo(s), {t / 1e9:.2f} GB, {f['licenca']}")
    print(f"Total {total / 1e9:.2f} GB; precisa de cerca de {2.1 * total / 1e9:.1f} GB livres (zip e extraído); "
          f"livres em {destino}: {livre / 1e9:.1f} GB")
    if a.simular:
        return 0
    if livre < 2.1 * total:
        raise SystemExit("Espaço livre insuficiente no destino.")
    prog = Progresso(Path(a.dados) / "acervo" / "download.json", [f["id"] for f, _, _ in plano])
    try:
        for f, arqs, t in plano:
            pasta = destino / f["id"]
            pasta.mkdir(parents=True, exist_ok=True)
            ja = 0
            for arq in arqs:
                caminho = baixar_arquivo(arq, pasta, prog, f["id"], ja, t)
                ja += arq["tamanho"]
                if caminho.suffix.lower() == ".zip":
                    prog.fonte(f["id"], estado="extraindo", arquivo=arq["nome"])
                    extrair(caminho, pasta, f.get("extrair_so"))
                    if not a.manter_zip:
                        caminho.unlink()
            raiz = pasta
            if f.get("marca"):
                achadas = sorted(pasta.rglob(f["marca"]), key=lambda p: len(p.parts))
                if not achadas:
                    raise RuntimeError(f"{f['id']}: {f['marca']} não apareceu depois da extração.")
                raiz = achadas[0].parent
            if f["formato"] != "so_baixar":
                registrar(a.dados, f, raiz)
            prog.fonte(f["id"], estado="pronto", raiz=str(raiz), baixado=t, total=t)
        if any(f["formato"] != "so_baixar" for f, _, _ in plano) and not a.sem_indice:
            for f, _, _ in plano:
                prog.fonte(f["id"], forcar=False, estado="indexando" if f["formato"] != "so_baixar" else "pronto")
            prog.gravar(forcar=True)
            subprocess.run([sys.executable, "-B", str(APP / "forge_acervo.py"), "--dados", str(a.dados)], check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for f, _, _ in plano:
                prog.fonte(f["id"], forcar=False, estado="pronto")
    except (RuntimeError, SystemExit, subprocess.CalledProcessError, OSError) as e:
        prog.d["erro"] = str(e)
        print("Falhou:", e)
        return 1
    finally:
        prog.d["fim"] = datetime.now().isoformat(timespec="seconds")
        prog.gravar(forcar=True)
    print("Pronto.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", type=Path, required=True, help="raiz de dados da The Forge")
    ap.add_argument("--fontes", nargs="*", help="ids de forge_fontes.json; sem nada, todas as do tipo zenodo")
    ap.add_argument("--fontes-json", type=Path, default=APP / "forge_fontes.json")
    ap.add_argument("--destino", help="onde as TCs ficam; padrão <dados>/acervo/imagens")
    ap.add_argument("--simular", action="store_true", help="só lista o que seria baixado, o tamanho e o espaço livre")
    ap.add_argument("--manter-zip", action="store_true")
    ap.add_argument("--sem-indice", action="store_true", help="não reindexa no fim")
    sys.exit(main(ap.parse_args()))
