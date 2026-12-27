"""Patch adicional: um ZIP só com tudo o que não cabe no pacote principal da Local Suite.

Leva o NEURO RT e as drenagens pélvicas. Por dentro são os mesmos pacotes de antes, guardados sem nova compressão, e
cada um continua conferido e instalado pelo seu próprio módulo.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import time
import zipfile
import zlib

NUMERO = 1
NOME = "LOCAL_SUITE_PATCH_ADICIONAL_%d.zip" % NUMERO
MANIFESTO = "patch-adicional.json"
ESQUEMA = "local-suite/patch-adicional/1"
ITENS = ("neuro-rt", "pelve-c19")
TITULOS = {"neuro-rt": "NEURO RT", "pelve-c19": "Drenagens pélvicas"}
LIMITE = 24 * 1024**3
FOLGA = 64 * 1024**2
BLOCO = 4 * 1024**2
TEMPORARIA = ".patch-adicional-"
EM_USO = "em-uso"
NAO_E_PATCH = "Este ZIP não é um patch da Local Suite."
SAIU_O_LUNG = "Este ZIP é do LUNG RT, o rastreio pulmonar, que saiu da Local Suite. Ele não será instalado."
INCOMPLETO = "O patch adicional está incompleto."

ZIP_RUIM = (zipfile.BadZipFile, zlib.error, struct.error, EOFError)
ILEGIVEL = ZIP_RUIM + (KeyError, ValueError, RuntimeError)


class PatchInvalido(ValueError):
    pass


class _Trecho(io.RawIOBase):
    """Um pacote lido no lugar, de dentro do patch, onde está guardado sem compressão."""

    def __init__(self, arquivo, membro):
        # GUARDA: o tamanho do nome e do extra vale o do cabeçalho local, que pode diferir do índice do ZIP.
        arquivo.seek(membro.header_offset + 26)
        self.arquivo, self.tamanho, self.pos = arquivo, membro.file_size, 0
        self.inicio = membro.header_offset + 30 + sum(struct.unpack("<HH", arquivo.read(4)))

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, onde, de=0):
        self.pos = max(0, (0, self.pos, self.tamanho)[de] + onde)
        return self.pos

    def readinto(self, destino):
        self.arquivo.seek(self.inicio + self.pos)
        lido = self.arquivo.readinto(memoryview(destino)[:max(0, self.tamanho - self.pos)])
        self.pos += lido
        return lido


def identificar(pacote):
    """Diz qual dos itens um ZIP avulso é, pelo conteúdo. O nome do arquivo não conta."""
    import radai_pelve_patch as pelve
    fontes = set(pelve.catalogo())
    try:
        with zipfile.ZipFile(pacote) as z:
            nomes = set(z.namelist())
            if MANIFESTO in nomes:
                return "adicional"
            if nomes == fontes:
                return "pelve-c19"
            manifestos = [n for n in nomes if n.count("/") <= 2 and n.rsplit("/", 1)[-1] == "release-manifest.json"]
            if len(manifestos) != 1 or z.getinfo(manifestos[0]).file_size > 8 * 1024**2:
                raise PatchInvalido(NAO_E_PATCH)
            manifesto = json.loads(z.read(manifestos[0]))
    except PatchInvalido:
        raise
    except ILEGIVEL as e:
        raise PatchInvalido(NAO_E_PATCH) from e
    item = manifesto.get("plugin_id") if isinstance(manifesto, dict) else None
    if item not in ITENS:
        raise PatchInvalido(SAIU_O_LUNG if item == "lung-rt" else NAO_E_PATCH)
    return item


def _item_valido(i):
    return (isinstance(i, dict) and all(isinstance(i.get(c), str) for c in ("id", "arquivo", "sha256"))
            and type(i.get("tamanho")) is int and i["tamanho"] > 0 and re.fullmatch(r"[0-9a-f]{64}", i["sha256"]) is not None)


def ler(pacote):
    """Confere o índice do patch sem ler os pacotes de dentro, que somam gigabytes.

    GUARDA: o sha256 de cada pacote fica no índice para conferência à mão e não é refeito aqui nem na instalação. O que é
    instalado já passa, arquivo por arquivo, pelo SHA-256 da receita que mora no app, antes de o item ser ativado.
    """
    try:
        with zipfile.ZipFile(pacote) as z:
            if z.getinfo(MANIFESTO).file_size > 64 * 1024:
                raise PatchInvalido(NAO_E_PATCH)
            indice = json.loads(z.read(MANIFESTO))
            membros = z.infolist()
    except PatchInvalido:
        raise
    except ILEGIVEL + (OSError,) as e:
        raise PatchInvalido(NAO_E_PATCH) from e
    itens = indice.get("itens") if isinstance(indice, dict) else None
    if not isinstance(itens, list) or not itens or indice.get("schema") != ESQUEMA or not all(map(_item_valido, itens)):
        raise PatchInvalido(NAO_E_PATCH)
    ids = [i["id"] for i in itens]
    if len(set(ids)) != len(ids) or not set(ids) <= set(ITENS):
        raise PatchInvalido("O patch adicional traz um item que esta versão não conhece. Atualize a Local Suite.")
    if sorted(m.filename for m in membros) != sorted([MANIFESTO, *(i["arquivo"] for i in itens)]):
        raise PatchInvalido(INCOMPLETO)
    dentro = {m.filename: m for m in membros}
    for i in itens:
        m = dentro[i["arquivo"]]
        if ("/" in i["arquivo"] or "\\" in i["arquivo"] or m.compress_type != zipfile.ZIP_STORED or m.flag_bits & 1
                or not m.file_size == m.compress_size == i["tamanho"]):
            raise PatchInvalido(INCOMPLETO)
    if sum(i["tamanho"] for i in itens) > LIMITE:
        raise PatchInvalido(NAO_E_PATCH)
    return indice


def _copiar(origem, destino):
    soma, feito = hashlib.sha256(), 0
    while bloco := origem.read(BLOCO):
        soma.update(bloco)
        destino.write(bloco)
        feito += len(bloco)
    return soma.hexdigest(), feito


def juntar(pacotes, saida, log=print):
    """Reúne os ZIPs avulsos num só. `pacotes` é {item: caminho}; a ordem do índice é a da instalação."""
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    if not pacotes or not set(pacotes) <= set(ITENS):
        raise PatchInvalido("Nenhum item válido para o patch adicional.")
    for item, caminho in pacotes.items():
        if identificar(caminho) != item:
            raise PatchInvalido("O pacote de %s não confere." % TITULOS[item])
    precisa = sum(Path(p).stat().st_size for p in pacotes.values()) + FOLGA
    if shutil.disk_usage(saida).free < precisa:
        raise PatchInvalido("Reserve %.1f GB livres para o patch adicional." % (precisa / 1e9))
    final = saida / NOME
    with tempfile.TemporaryDirectory(dir=saida, prefix=".patch-") as tmp:
        novo = Path(tmp) / NOME
        itens = []
        with zipfile.ZipFile(novo, "x", zipfile.ZIP_STORED, allowZip64=True) as z:
            for item in (i for i in ITENS if i in pacotes):
                origem = Path(pacotes[item])
                entrada = zipfile.ZipInfo(origem.name, (1980, 1, 1, 0, 0, 0))
                entrada.file_size = tamanho = origem.stat().st_size
                log("%s: %.2f GB" % (TITULOS[item], tamanho / 1e9))
                with origem.open("rb") as de, z.open(entrada, "w", force_zip64=True) as para:
                    sha, feito = _copiar(de, para)
                if feito != tamanho:
                    raise PatchInvalido("O pacote de %s mudou durante a cópia." % TITULOS[item])
                itens.append(dict(id=item, titulo=TITULOS[item], arquivo=origem.name, tamanho=tamanho, sha256=sha))
            indice = dict(schema=ESQUEMA, numero=NUMERO, itens=itens)
            z.writestr(zipfile.ZipInfo(MANIFESTO, (1980, 1, 1, 0, 0, 0)), json.dumps(indice, ensure_ascii=False, indent=1))
        ler(novo)
        os.replace(novo, final)
    return final


def _pelve_pronta(estacao):
    import radai_pelve_patch as pelve
    pasta = Path(estacao) / "modelos" / "pelve_c19"
    return pasta.is_dir() and all(pelve._verificado(pasta / n, t, h) for n, (t, h, _) in pelve.catalogo().items())


@contextlib.contextmanager
def _temporaria(estacao):
    """Pasta de passagem no volume da estação, que é o disco cujo espaço `instalar` mede; o TEMP do Windows pode ser outro, menor."""
    with tempfile.TemporaryDirectory(dir=estacao, prefix=TEMPORARIA, ignore_cleanup_errors=True) as tmp:
        # GUARDA: enquanto este arquivo está aberto o Windows não o apaga; é assim que a faxina sabe que a pasta tem dono vivo.
        with open(Path(tmp) / EM_USO, "xb"):
            pasta = Path(tmp) / "p"
            pasta.mkdir()
            yield pasta


def _instalar_um(item, origem, estacao, emitir, termos):
    """`origem` é "online", o caminho de um pacote avulso ou o próprio pacote aberto dentro do patch."""
    import radai_install_profile
    if not radai_install_profile.completo(estacao):
        raise PatchInvalido("Disponível na Local Suite completa")
    if item == "pelve-c19":
        import radai_pelve_patch as pelve
        if not pelve.compativel(estacao):
            raise PatchInvalido("As drenagens pélvicas exigem a base 9.0 ou superior completa.")
        if _pelve_pronta(estacao):
            return
        with _temporaria(estacao) as tmp:
            if origem == "online":
                emitir({"stage": "downloading"})
                origem = pelve.montar(tmp, rede=True, log=lambda t: emitir({"stage": "downloading", "label": str(t).strip()[:120]}))
            else:
                emitir({"stage": "verifying"})
            pelve.instalar(origem, estacao)
        return
    import radai_plugin_bootstrap as plugins
    with contextlib.ExitStack() as fim:
        if origem != "online":
            pasta = fim.enter_context(_temporaria(estacao))
            emitir({"stage": "extracting"})
            with zipfile.ZipFile(origem) as pacote:
                plugins._extract(pacote, pasta, item, progress=emitir)
            origem = pasta
        linha = plugins.install_selection(estacao, {"terms_mode": termos, "plugins": [{"id": item, "source": str(origem)}]}, emitir)[0]
    if not linha["ok"]:
        raise PatchInvalido(linha["reason"])


def itens_do(pacote):
    """O que há num ZIP trazido: o patch inteiro ou um dos pacotes avulsos."""
    item = identificar(pacote)
    if item == "adicional":
        return ler(pacote)["itens"]
    return [dict(id=item, tamanho=Path(pacote).stat().st_size)]


def _limpar_sobras(estacao):
    """Uma queda no meio da extração deixa gigabytes para trás. Só sai o que já não pode estar em uso."""
    for sobra in estacao.glob(TEMPORARIA + "*"):
        with contextlib.suppress(OSError):
            marca = sobra / EM_USO
            if marca.is_file():
                marca.unlink()
            elif time.time() - sobra.stat().st_mtime <= 24 * 3600:
                continue
            shutil.rmtree(sobra)


def instalar(pacote, estacao, progresso=None, termos="installer-v2", so=None):
    """Instala item por item. Falha num item não desfaz nem impede os outros; o retorno diz o que houve com cada um.

    `pacote` é o ZIP do patch, um dos pacotes avulsos ou "online"; `termos` diz onde o aceite foi dado; `so` limita os itens.
    """
    estacao = Path(estacao).resolve(strict=True)
    _limpar_sobras(estacao)
    online = str(pacote) == "online"
    itens = [dict(id=i, tamanho=0) for i in ITENS] if online else itens_do(pacote)
    fim = []
    for i in itens:
        item = i["id"]
        if so is not None and item not in so:
            continue
        emitir = lambda e, item=item: progresso(dict(e, plugin_id=item)) if progresso else None
        try:
            if shutil.disk_usage(estacao).free < 2 * i["tamanho"] + FOLGA:
                raise PatchInvalido("Espaço insuficiente: reserve %.1f GB livres." % ((2 * i["tamanho"] + FOLGA) / 1e9))
            if "arquivo" in i:
                with open(pacote, "rb", buffering=0) as bruto, zipfile.ZipFile(bruto) as z:
                    _instalar_um(item, io.BufferedReader(_Trecho(bruto, z.getinfo(i["arquivo"])), BLOCO), estacao, emitir, termos)
            else:
                _instalar_um(item, "online" if online else Path(pacote), estacao, emitir, termos)
            fim.append({"id": item, "ok": True})
            emitir({"stage": "complete"})
        except Exception as e:
            motivo = "O arquivo do patch está corrompido. Copie o ZIP de novo." if isinstance(e, ZIP_RUIM) else str(e)
            fim.append({"id": item, "ok": False, "reason": motivo or type(e).__name__})
            emitir({"stage": "failed", "reason": fim[-1]["reason"]})
    return fim


def run_external(plan, progress, *, suite_root, host_python=None):
    """Entrada do instalador que roda com o app fechado, aberto pelas Configurações."""
    fim = instalar(plan.get("path") or "online", suite_root, lambda e: progress(dict(e, item=TITULOS[e["plugin_id"]])), "app", plan.get("itens"))
    falhas = [i for i in fim if not i["ok"]]
    if falhas or not fim:
        raise PatchInvalido("; ".join("%s: %s" % (TITULOS[i["id"]], i["reason"]) for i in falhas) or NAO_E_PATCH)
    return {"state": "ready", "active_version": str(NUMERO)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--suite-root", required=True)
    p.add_argument("--pacote", required=True, help="o ZIP do patch, um dos pacotes avulsos, ou online")
    a = p.parse_args()
    fim = instalar(a.pacote, a.suite_root, lambda e: print(json.dumps(e, ensure_ascii=True), flush=True))
    print(json.dumps({"plugins": fim}, ensure_ascii=True), flush=True)
    return 0 if all(i["ok"] for i in fim) else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
