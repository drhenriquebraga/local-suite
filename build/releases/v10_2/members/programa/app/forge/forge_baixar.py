"""Baixa, online, os acervos públicos de TC e RM listados em forge_fontes.json, e registra cada um para o índice.

Só roda com internet: as fontes não entram no instalador. Numa estação sem internet, o acervo chega pelo bundle
offline (Forge-Offline.ps1), montado numa estação que baixou.

- zenodo: baixa os arquivos do registro, retoma download interrompido, confere o MD5 do Zenodo e extrai; com
  extrair_so, extrai só os membros que casam com os padrões e descarta o resto.
- http: baixa os arquivos listados (com retomada e conferência do tamanho) e extrai.
- tcia: lê as séries da coleção na API pública do TCIA, recusa série de licença não comercial, baixa as estruturas
  (RTSTRUCT ou SEG) e só as séries de imagem que elas referenciam, e converte cada par para NIfTI (forge_dicom.py).
- manual: não baixa; a pessoa baixa no navegador e importa a pasta pelo Banco local.

Depois do download o acervo é registrado em <dados>/acervo/acervos.json, com o tamanho em disco, e indexado.
O progresso vai para <dados>/acervo/download.json, que a tela lê.

Uso: python forge_baixar.py --dados <raiz de dados> [--fontes id ...] [--destino pasta] [--simular] [--limite N]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import fnmatch
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from forge_integridade import licenca_publica, pasta_local, trava, validar_id
import tempfile
SEM_REDE = ("Sem acesso ao repositório. Rode a partir de um computador com Internet e livre acesso aos repositórios; "
            "numa estação offline, o acervo chega pelo bundle offline.")
INDICE_MAX_S = 6 * 3600
AGENTE = "TheForge/1.0 (download de acervo publico)"
AUTOMATICOS = ("zenodo", "tcia", "http")
NBIA = "https://services.cancerimagingarchive.net/nbia-api/services/v1"


def ler_json(p, padrao=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else padrao


def gravar_json(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=p.parent, encoding="utf-8", delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(f.name, p)


def pedir(url, inicio=0, tempo=60, fim=""):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, **({"Range": f"bytes={inicio}-{fim}"} if inicio or fim != "" else {})})
    return urllib.request.urlopen(req, timeout=tempo)


def tamanho_em_disco(pasta):
    total = 0
    for raiz, _dirs, arquivos in os.walk(pasta):
        for a in arquivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def licenca_comercial(nome):
    """Licença que permite uso comercial. Não comercial (NC) e sem licença declarada ficam de fora."""
    return licenca_publica(nome)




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
    """Baixa com retomada. Confere o MD5 quando a fonte o publica; senão, o tamanho."""
    final = pasta / arq["nome"]
    if final.is_file() and (not arq.get("tamanho") or final.stat().st_size == arq["tamanho"]):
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
    if arq.get("md5"):
        prog.fonte(fid, estado="conferindo MD5", arquivo=arq["nome"])
        h = hashlib.md5()
        with open(parcial, "rb") as f:
            for bloco in iter(lambda: f.read(1 << 22), b""):
                h.update(bloco)
        if h.hexdigest() != arq["md5"]:
            parcial.unlink()
            raise RuntimeError(f"{arq['nome']}: MD5 não confere com a fonte; o arquivo foi descartado.")
    elif arq.get("tamanho") and parcial.stat().st_size != arq["tamanho"]:
        parcial.unlink()
        raise RuntimeError(f"{arq['nome']}: tamanho diferente do publicado; o arquivo foi descartado.")
    parcial.replace(final)
    return final


def _quer(nome, padroes):
    return not padroes or any(fnmatch.fnmatch(nome, p) or fnmatch.fnmatch(nome, p + "/*") for p in padroes)


def extrair(arquivo, destino, so=None):
    """Extrai zip ou tar sem deixar entrada sair da pasta (nome absoluto, com .. ou link). Com so, só os membros que casam."""
    raiz = destino.resolve()

    def dentro(nome):
        alvo = (destino / nome).resolve()
        if raiz != alvo and raiz not in alvo.parents:
            raise RuntimeError(f"{arquivo.name}: entrada fora da pasta, extração recusada.")

    if zipfile.is_zipfile(arquivo):
        with zipfile.ZipFile(arquivo) as z:
            for info in z.infolist():
                dentro(info.filename)
            for info in z.infolist():
                if not info.is_dir() and _quer(info.filename, so):
                    z.extract(info, destino)
        return
    with tarfile.open(arquivo) as t:
        membros = []
        for m in t.getmembers():
            dentro(m.name)
            if m.issym() or m.islnk() or m.isdev():
                continue
            nome = os.path.basename(m.name)
            # GUARDA: os tar do Decathlon trazem os arquivos ocultos "._*" do macOS, que o nibabel não lê.
            if m.isfile() and not nome.startswith("._") and _quer(m.name, so):
                membros.append(m)
        t.extractall(destino, members=membros)




def series_tcia(colecao):
    url = f"{NBIA}/getSeries?" + urllib.parse.urlencode({"Collection": colecao})
    try:
        with pedir(url, tempo=120) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise SystemExit(f"{SEM_REDE} ({type(e).__name__})")


def plano_tcia(f):
    series = series_tcia(f["colecao"])
    abertas = [s for s in series if licenca_comercial(s.get("LicenseName"))]
    estruturas = [s for s in abertas if s["Modality"] in ("RTSTRUCT", "SEG")]
    estudos = {s["StudyInstanceUID"] for s in estruturas}
    imagens = [s for s in abertas if s["StudyInstanceUID"] in estudos and s["Modality"] in f.get("imagem", ["CT"])]
    total = sum(int(s.get("FileSize") or 0) for s in estruturas + imagens)
    return dict(estruturas=estruturas, imagens=imagens, total=total, recusadas=len(series) - len(abertas))


def baixar_serie_tcia(uid, pasta):
    """Baixa uma série pelo getImage do TCIA e extrai os DICOM em pasta/<uid>/."""
    alvo = pasta / uid
    if alvo.is_dir() and any(alvo.iterdir()):
        return alvo
    pasta.mkdir(parents=True, exist_ok=True)
    zipado = pasta / f"{uid}.zip"
    url = f"{NBIA}/getImage?" + urllib.parse.urlencode({"SeriesInstanceUID": uid})
    for tentativa in range(5):
        try:
            with pedir(url, tempo=300) as r, open(zipado, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            extrair(zipado, alvo)
            break
        # GUARDA: a conexão que cai no meio deixa um zip cortado; sem apagar o que saiu dele, a série incompleta passaria por inteira.
        except (OSError, http.client.HTTPException, zipfile.BadZipFile, tarfile.TarError):
            shutil.rmtree(alvo, ignore_errors=True)
            time.sleep(5 * (tentativa + 1))
    else:
        raise RuntimeError(SEM_REDE)
    zipado.unlink(missing_ok=True)
    return alvo


def baixar_tcia(f, plano, destino, prog, manter_dicom=False, limite=0):
    """Um caso por série de imagem referenciada por estruturas: destino/<id>/imagem.nii.gz e destino/<id>/estruturas/."""
    import forge_dicom
    tmp = destino / "_dicom"
    mapa_arq = destino / "_casos.json"
    mapa = ler_json(mapa_arq, {})
    imagens = {s["SeriesInstanceUID"]: s for s in plano["imagens"]}
    por_estudo = defaultdict(list)
    for e in plano["estruturas"]:
        por_estudo[e["StudyInstanceUID"]].append(e)
    usados = set(mapa.values())
    feitos, falhas, baixado = 0, [], 0
    total_casos = len(por_estudo)
    for n_estudo, estudo in enumerate(sorted(por_estudo), 1):
        if limite and feitos >= limite:
            break
        conjuntos = []
        for e in por_estudo[estudo]:
            try:
                pasta = baixar_serie_tcia(e["SeriesInstanceUID"], tmp)
            except RuntimeError as erro:
                falhas.append(str(erro))
                continue
            conjuntos.extend(forge_dicom.varrer(pasta)[1])
            baixado += int(e.get("FileSize") or 0)
        refs = set().union(*[c["refs"] for c in conjuntos]) if conjuntos else set()
        alvos = [u for u in refs if u in imagens] or [u for u, s in imagens.items() if s["StudyInstanceUID"] == estudo]
        for uid in sorted(alvos):
            s = imagens[uid]
            cid = mapa.get(uid)
            if cid is None:
                cid = s["PatientID"]
                if cid in usados:
                    cid = f"{s['PatientID']}_s{s.get('SeriesNumber', len(usados))}"
                while cid in usados:
                    cid += "b"
                mapa[uid] = cid
                usados.add(cid)
                gravar_json(mapa_arq, mapa)
            validar_id(cid)
            if (destino / cid / "ficha.json").is_file():
                feitos += 1
                continue
            prog.fonte(f["id"], forcar=False, estado="baixando", arquivo=cid, baixado=baixado, total=plano["total"],
                       casos_feitos=feitos, casos_total=total_casos)
            try:
                pasta = baixar_serie_tcia(uid, tmp)
                baixado += int(s.get("FileSize") or 0)
                series, _ = forge_dicom.varrer(pasta)
                serie = series.get(uid)
                permitidos = [c for c in conjuntos if c["refs"] or len(alvos) == 1]
                ligados = forge_dicom.casar({uid: serie}, permitidos)[0][2] if serie else []
                if serie is None or not ligados:
                    continue
                prog.fonte(f["id"], forcar=False, estado="convertendo", arquivo=cid)
                ficha = forge_dicom.converter_caso(serie, ligados, destino / cid)
                falhas.extend(f"{cid}: {erro}" for erro in ficha.get("falhas", []))
                ficha.update(colecao=f["colecao"], licenca=s.get("LicenseName"), licenca_url=s.get("LicenseURI"),
                             doi=s.get("CollectionURI"))
                gravar_json(destino / cid / "ficha.json", ficha)
                feitos += 1
            except (RuntimeError, ValueError, OSError) as erro:
                falhas.append(f"{cid}: {str(erro)[:200]}")
            finally:
                if not manter_dicom:
                    shutil.rmtree(tmp / uid, ignore_errors=True)
        if not manter_dicom:
            for e in por_estudo[estudo]:
                shutil.rmtree(tmp / e["SeriesInstanceUID"], ignore_errors=True)
        prog.fonte(f["id"], forcar=False, casos_feitos=feitos, casos_total=total_casos, estudo=n_estudo)
    if not manter_dicom:
        shutil.rmtree(tmp, ignore_errors=True)
    return feitos, falhas




def registrar(dados, fonte, raiz):
    with trava(Path(dados) / "acervo", "registro", espera=3600):
        _registrar(dados, fonte, raiz)


def _registrar(dados, fonte, raiz):
    arq = Path(dados) / "acervo" / "acervos.json"
    reg = ler_json(arq, {"acervos": []})
    campos = ("nome", "formato", "tc", "pasta_caso", "estruturas", "licenca", "classe_licenca", "atribuicao", "fonte",
              "segmentacao", "modalidade", "regiao")
    novo = dict(id=fonte["id"], raiz=str(raiz), origem="baixado pela The Forge",
                baixado_em=datetime.now().isoformat(timespec="seconds"), tamanho_bytes=tamanho_em_disco(raiz),
                **{k: fonte[k] for k in campos if k in fonte})
    reg["acervos"] = [a for a in reg["acervos"] if a["id"] != fonte["id"]] + [novo]
    gravar_json(arq, reg)


def indexar_acervos(dados, ids):
    """Indexa num processo à parte. O limite é folgado: só existe para um disco que sumiu não prender o pedido para sempre."""
    try:
        subprocess.run([sys.executable, "-B", str(APP / "forge_acervo.py"), "--dados", str(dados), "--acervo", *ids],
                       check=True, timeout=INDICE_MAX_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"A indexação passou de {INDICE_MAX_S // 3600} horas e foi encerrada. Confira o disco e tente de novo.") from None


def planejar(f):
    if f["tipo"] == "zenodo":
        arqs = arquivos_zenodo(f["registro"])
        return dict(arquivos=arqs, total=sum(x["tamanho"] for x in arqs))
    if f["tipo"] == "http":
        return dict(arquivos=list(f["arquivos"]), total=sum(int(x.get("tamanho") or 0) for x in f["arquivos"]))
    return plano_tcia(f)


def espaco_necessario(f, plano, limite=0):
    if f["tipo"] == "tcia":
        disco = int(f.get("tamanho_disco") or plano["total"])
        if limite:
            estudos = len({s["StudyInstanceUID"] for s in plano["estruturas"]}) or 1
            disco = disco * min(limite, estudos) // estudos
        return disco + min(2 * 10**9, plano["total"])
    if f.get("extrair_so"):
        return plano["total"] + int(f.get("tamanho_disco") or plano["total"])
    return int(2.1 * plano["total"])


def main(a):
    todas = ler_json(a.fontes_json)["fontes"]
    escolhidas = [f for f in todas if f["tipo"] in AUTOMATICOS and (not a.fontes or f["id"] in a.fontes)]
    manuais = [f["id"] for f in todas if f["tipo"] == "manual" and (not a.fontes or f["id"] in a.fontes)]
    if manuais:
        print("Manual, sem download automático:", ", ".join(manuais))
    destino = Path(a.destino) if a.destino else Path(a.dados) / "acervo" / "imagens"
    planos = [(f, planejar(f)) for f in escolhidas]
    pasta_local(a.dados)
    destino = pasta_local(destino)
    destino.mkdir(parents=True, exist_ok=True)
    livre = shutil.disk_usage(destino).free
    precisa = sum(espaco_necessario(f, p, a.limite) for f, p in planos)
    for f, p in planos:
        extra = f", {p['recusadas']} séries recusadas por licença não comercial" if p.get("recusadas") else ""
        print(f"{f['id']}: {p['total'] / 1e9:.2f} GB para baixar, {f['licenca']}{extra}")
    print(f"Precisa de cerca de {precisa / 1e9:.1f} GB livres; livres em {destino}: {livre / 1e9:.1f} GB")
    if a.simular:
        return 0
    if livre < precisa:
        raise SystemExit("Espaço livre insuficiente no destino.")
    with trava(Path(a.dados) / "acervo", "download", espera=0):
        return baixar(a, planos, destino)


def baixar(a, planos, destino):
    prog = Progresso(Path(a.dados) / "acervo" / "download.json", [f["id"] for f, _ in planos])
    indexar = []
    try:
        for f, p in planos:
            pasta = destino / f["id"]
            if f.get("extrair_so"):
                pasta = Path(tempfile.mkdtemp(dir=destino, prefix=f["id"] + "_"))
            pasta.mkdir(parents=True, exist_ok=True)
            if f["tipo"] == "tcia":
                feitos, falhas = baixar_tcia(f, p, pasta, prog, a.manter_dicom, a.limite)
                if not feitos:
                    raise RuntimeError(f"{f['id']}: nenhum caso convertido. " + "; ".join(falhas[:3]))
                prog.fonte(f["id"], falhas=falhas[:20])
                raiz = pasta
            else:
                ja = 0
                for arq in p["arquivos"]:
                    caminho = baixar_arquivo(arq, pasta, prog, f["id"], ja, p["total"])
                    ja += int(arq.get("tamanho") or 0)
                    if caminho.suffix.lower() in (".zip", ".tar", ".tgz", ".gz") and (zipfile.is_zipfile(caminho) or tarfile.is_tarfile(caminho)):
                        prog.fonte(f["id"], estado="extraindo", arquivo=arq["nome"])
                        extrair(caminho, pasta, f.get("extrair_so"))
                        if not a.manter_zip:
                            caminho.unlink()
                raiz = pasta / f["raiz_rel"] if f.get("raiz_rel") else pasta
                if f.get("marca"):
                    achadas = sorted(pasta.rglob(f["marca"]), key=lambda x: len(x.parts))
                    if not achadas:
                        raise RuntimeError(f"{f['id']}: {f['marca']} não apareceu depois da extração.")
                    raiz = achadas[0].parent
            if f["formato"] != "so_baixar":
                registrar(a.dados, f, raiz)
                indexar.append(f["id"])
            prog.fonte(f["id"], estado="indexando" if f["formato"] != "so_baixar" else "pronto", raiz=str(raiz),
                       baixado=p["total"], total=p["total"])
        if indexar and not a.sem_indice:
            indexar_acervos(a.dados, indexar)
        for fid in indexar:
            prog.fonte(fid, forcar=False, estado="pronto")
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
    ap.add_argument("--fontes", nargs="*", help="ids de forge_fontes.json; sem nada, todas as de download automático")
    ap.add_argument("--fontes-json", type=Path, default=APP / "forge_fontes.json")
    ap.add_argument("--destino", help="onde as imagens ficam; padrão <dados>/acervo/imagens")
    ap.add_argument("--simular", action="store_true", help="só lista o que seria baixado, o tamanho e o espaço livre")
    ap.add_argument("--limite", type=int, default=0, help="tcia: no máximo N casos (teste)")
    ap.add_argument("--manter-zip", action="store_true")
    ap.add_argument("--manter-dicom", action="store_true", help="tcia: guarda o DICOM baixado ao lado do NIfTI")
    ap.add_argument("--sem-indice", action="store_true", help="não reindexa no fim")
    sys.exit(main(ap.parse_args()))
