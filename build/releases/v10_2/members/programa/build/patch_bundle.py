"""Patch cumulativo do SETUP sobre 9.0. Não varre a estação nem executa pesos."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import urllib.request
from zipfile import ZipFile, ZIP_DEFLATED

BASE = "9.0"
IMPRESSAO = "77e9eea62abc5ec6f93d759c517f654dc2b553f1d17969b085e8a56d5ee60d91"
INDICE = "programa/build/patch-setup.json"
ESPELHO = "https://drhenriquebraga.com.br/_distribuicao/radioterapia-ai/local-suite/atualizacoes"



APROVADOS = {
    "modelos/musculos_ombro/contrast_agnostic_wholebody_model.pth": (
        104884148, "45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c",
        "MIT", "https://zenodo.org/records/21929873", "McKay MJ, Weber KA 2nd, Wesselink EO, et al."),
    "modelos/musculos_ombro/contrast_agnostic_wholebody_model.json": (
        10555, "82c74f854ab74d8770e6e2b9a240bd23ccc646a7b71b13e6cfd8f9919d2acb26",
        "MIT", "https://zenodo.org/records/21929873", "McKay MJ, Weber KA 2nd, Wesselink EO, et al."),
}
MINIMOS = {"programa/entrega.txt", "programa/_requisitos.json", "programa/build/requisitos.py",
           "programa/packager/UPDATE.ps1", "programa/packager/prepare.ps1",
           "programa/build/patch_bundle.py", "programa/app/radai_watcher.py",
           "START_HERE_TO_INSTALL_LOCAL_SUITE.cmd", "programa/NOTICE"}


def partes(v):
    if not isinstance(v, str) or not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}", v):
        raise ValueError("Invalid version. Use, for example, 9.0 or 9.6.1.")
    return (tuple(map(int, v.split("."))) + (0, 0))[:4]


def selo(pasta):
    return dict(l.split("=", 1) for l in (Path(pasta) / "entrega.txt").read_text(
        encoding="utf-8-sig").splitlines() if "=" in l and not l.startswith("#"))


def caminho(raiz, nome):
    partes_nome = nome.split("/")
    if (any(p in ("", ".", "..") or p.endswith((" ", ".")) for p in partes_nome)
            or any(c in nome for c in "\\:\0") or PurePosixPath(nome).is_absolute()):
        raise ValueError("Invalid path in the patch.")
    raiz = Path(raiz).resolve()
    alvo = raiz.joinpath(*partes_nome)
    if alvo.resolve() != alvo or any(p.is_symlink() for p in [alvo, *alvo.parents] if p != raiz):
        raise ValueError("The patch does not accept shortcuts or redirects.")
    return alvo


def publico(nome):
    n = nome.lower()
    return (n in ("readme.txt", "start_here_to_install_local_suite.cmd") or
            (n.startswith("programa/") and not set(n.split("/")) &
             {"modelos", "python", "ts_weights", "_radai_dados", "registro", ".git", "plugins",
              "licencas_componentes.json", "protocolos_proprios.json", "nomes_proprios.json",
              "radai_watcher.config", "diagnostico.json", "acervos"}
             and not n.endswith((".nii", ".nii.gz", ".dcm", ".pt", ".pth", ".ckpt",
                                 ".onnx", ".safetensors", ".zip", ".log", ".env"))))


def indice_da_receita(membros):
    """Gera o último membro da receita reproduzível, antes do manifesto e do SHA do ZIP."""
    membros = list(membros)
    lista = {m["name"]: m["sha256"] for m in membros}
    if (not MINIMOS.issubset(lista) or INDICE in lista or
            len({n.casefold() for n in lista}) != len(membros) or not all(map(publico, lista))
            or any(not re.fullmatch("[0-9a-f]{64}", sha) for sha in lista.values())):
        raise ValueError("The SETUP is incomplete or not in the public inventory.")
    return json.dumps({"schema": 1, "files": lista,
                       "resources": sorted({r[1] for r in APROVADOS.values()})},
                      sort_keys=True).encode("ascii")


def indexar(arquivo):
    """Executado no empacotador após a filtragem dos arquivos públicos versionados."""
    with ZipFile(arquivo, "a", ZIP_DEFLATED) as z:
        dados = indice_da_receita({"name": n, "sha256": hashlib.sha256(z.read(n)).hexdigest()}
                                  for n in z.namelist())
        z.writestr(INDICE, dados)


def validar_indice(z):
    dados = json.loads(z.read(INDICE))
    nomes = z.namelist()
    if (dados.get("schema") != 1 or len({n.casefold() for n in nomes}) != len(nomes)
            or not MINIMOS.issubset(nomes) or not all(map(publico, nomes))
            or set(dados["files"]) != set(nomes) - {INDICE}
            or dados.get("resources") != sorted({r[1] for r in APROVADOS.values()})
            or any(hashlib.sha256(z.read(n)).hexdigest() != sha for n, sha in dados["files"].items())):
        raise ValueError("The patch index does not match the SETUP.")


def catalogo(raiz):
    nomes = set()
    modelos = set()
    for nome, (n, sha, licenca, fonte, credito) in APROVADOS.items():
        caminho(raiz, nome)
        if (not re.fullmatch(r"modelos/[a-z0-9_]+/[\w./-]+\.(?:pth|pt|onnx|safetensors|json|txt)", nome)
                or nome.casefold() in nomes or not isinstance(n, int) or n <= 0
                or not re.fullmatch("[0-9a-f]{64}", sha)
                or licenca not in {"CC-BY-4.0", "CC0-1.0", "MIT", "Apache-2.0", "BSD-3-Clause"}
                or not fonte.startswith("https://") or not credito.strip()
                or any(t not in (Path(raiz) / "NOTICE").read_text(encoding="utf-8-sig")
                       for t in (credito, licenca, fonte))):
            raise ValueError("An additional component has no commercial permission, "
                             "credit or valid checksum.")
        nomes.add(nome.casefold())
        modelos.add(nome.split("/")[1])
    return modelos


def registro_dos_modelos(raiz):
    src = (Path(raiz) / "app/radai_models.py").read_text(encoding="utf-8-sig")
    return next(ast.literal_eval(a.value) for a in ast.parse(src).body
                if isinstance(a, ast.Assign) and getattr(a.targets[0], "id", None) == "MODELOS")


def enderecos(raiz, nome, sha):
    """A fonte publica aprovada primeiro, e o espelho quando ela nao responde ou entrega outro arquivo."""
    versao = selo(raiz)["VERSAO"]
    partes(versao)
    _, ident, arquivo = nome.split("/", 2)
    publica = registro_dos_modelos(raiz).get(ident, {}).get("url_por_arquivo", {}).get(arquivo, "")
    if publica.startswith(APROVADOS[nome][3] + "/"):
        yield publica
    yield "%s/v%s/patch/%s.bin" % (ESPELHO, versao, sha)


def trazer(raiz, nome, arquivo, n, sha):
    ultimo = None
    for url in enderecos(raiz, nome, sha):
        try:
            with urllib.request.build_opener(SemRedirecionamento).open(url, timeout=60) as entrada:
                return copiar(entrada, arquivo, n, sha)
        except (OSError, ValueError) as erro:
            arquivo.unlink(missing_ok=True)
            ultimo = erro
    raise ultimo


def plano(raiz):
    import requisitos
    ids = catalogo(raiz)
    atual = requisitos.calcular(raiz)
    base = requisitos.calcular(raiz, sem_adicionais=ids) if ids else atual
    if (base["impressao"] != IMPRESSAO or not ids.issubset(atual["modelos"])
            or selo(raiz).get("BUNDLE_MINIMO") != BASE):
        raise ValueError("Python, the libraries or the models changed, and this "
                         "version has no patch for them.")
    if ids:

        registro = registro_dos_modelos(raiz)
        for ident in ids:
            item = registro[ident]
            prefixo = "modelos/" + ident + "/"
            arquivos = {prefixo + nome: (tam, item.get("sha256", {}).get(nome))
                        for nome, tam in item.get("arquivos", [])}
            if (not arquivos or any(item.get(k) for k in ("volumes","conteudo","derivados"))
                    or arquivos != {k: v[:2] for k, v in APROVADOS.items() if k.startswith(prefixo)}):
                raise ValueError("Model files or checksums do not match the patch. " + ident)
    return atual, base


def assinatura(arquivo):
    h = hashlib.sha256()
    with arquivo.open("rb") as entrada:
        for bloco in iter(lambda: entrada.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def faltantes(destino):
    faltam = {}
    for nome, item in APROVADOS.items():
        p = caminho(destino, nome)
        if not p.exists():
            faltam[nome] = item
        elif not p.is_file() or p.stat().st_size != item[0] or assinatura(p) != item[1]:
            raise ValueError("An existing file is different. Nothing was overwritten. " + nome)
    return faltam


def validar_estacao(raiz, destino, instalado, pacote):
    import requisitos
    atual, base = plano(raiz)
    origem = selo(destino)
    versao = origem.get("VERSAO")
    if (origem.get("PROJETO") != "LOCAL_SUITE" or instalado.get("versao") != versao
            or not partes(BASE) <= partes(versao) <= partes(selo(raiz).get("VERSAO"))
            or not (Path(destino) / "python/python.exe").is_file()
            or pacote["impressao"] != atual["impressao"]):
        raise ValueError("This installation is incomplete or does not match the base "
                         "of the patch.")
    recibo = Path(destino) / "bundle-origem.json"
    if recibo.is_file() and json.loads(recibo.read_text(encoding="utf-8-sig")).get("source") == "pending":
        raise ValueError("The installation of the package has not finished yet.")
    perfil = Path(destino) / "suite-profile.json"
    if perfil.is_file() and json.loads(perfil.read_text(encoding="utf-8-sig")).get("profile") != "full":
        raise ValueError("The patch needs the complete installation.")
    import importlib.util
    spec = importlib.util.spec_from_file_location("recibo_patch", Path(raiz) / "app/radai_pacote.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    versao_base = modulo.ler(destino).get("version")
    if not partes(BASE) <= partes(versao_base) <= partes(versao):
        raise ValueError("The package record does not match the base version.")

    antigos = instalado.get("modelos", {})
    if (not base["modelos"].items() <= antigos.items() <= atual["modelos"].items()
            or instalado.get("impressao") != requisitos.calcular(
                raiz, sem_adicionais=set(atual["modelos"]) - set(antigos))["impressao"]):
        raise ValueError("The components of this installation are different from base "
                         "9.0.")


def conferir_adicionais(raiz, destino, instalado, pacote):
    if not APROVADOS:
        return None
    try:
        validar_estacao(raiz, destino, instalado, pacote)
        pendentes = faltantes(destino)
        if pendentes:
            return False, ["PATCH_BYTES=%d" % sum(item[0] for item in pendentes.values()),
                           "The installer needs to add the components of this patch."]
        return True, []
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as erro:
        return False, [str(erro)]


class SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("The mirror cannot redirect the patch.")


def copiar(origem, saida, n, sha):
    h = hashlib.sha256()
    with saida.open("xb") as arq:
        while n:
            bloco = origem.read(min(n, 1024 * 1024))
            if not bloco:
                raise ValueError("An additional component is incomplete.")
            arq.write(bloco)
            h.update(bloco)
            n -= len(bloco)
        if origem.read(1) or h.hexdigest() != sha:
            raise ValueError("The size or the SHA-256 of an additional component is not "
                             "correct.")


def materializar(raiz, destino, itens, *, cache=None, rede=False, objetos=False):
    """Objetos de transporte por hash ou arquivos novos na estação. Nunca substitui."""
    catalogo(raiz)
    if any(APROVADOS.get(k) != v for k, v in itens.items()):
        raise ValueError("File not approved.")
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    total = sum(v[0] for v in itens.values())
    if shutil.disk_usage(destino).free < total * 2:
        raise OSError("Not enough space to prepare the additional components.")
    with tempfile.TemporaryDirectory(dir=destino, prefix=".patch-") as temp:
        preparados, digests, novos = {}, {}, []
        for nome, (n, sha, *_) in itens.items():
            alvo = caminho(destino, sha + ".bin" if objetos else nome)
            if alvo in preparados:
                continue
            print("  %s (%.1f MB)" % (nome, n / 1e6), flush=True)
            arquivo = Path(temp) / str(len(preparados))
            local = caminho(cache, nome if objetos else sha + ".bin") if cache else None
            if local and local.is_file():
                with local.open("rb") as entrada:
                    copiar(entrada, arquivo, n, sha)
            elif rede:
                trazer(raiz, nome, arquivo, n, sha)
            else:
                raise ValueError("A component of the patch folder is missing. " + nome)
            preparados[alvo] = arquivo
            digests[alvo] = sha
        try:
            for alvo, arq in preparados.items():
                alvo.parent.mkdir(parents=True, exist_ok=True)
                caminho(destino, alvo.relative_to(destino).as_posix())
                if os.name == "nt":

                    arq.rename(alvo)
                else:
                    os.link(arq, alvo)
                novos.append(alvo)
                if assinatura(alvo) != digests[alvo]:
                    raise ValueError("Read error after the copy.")
        except BaseException:
            for p in reversed(novos):
                p.unlink(missing_ok=True)
            raise


def montar(raiz, saida, programa, bundle, *, cache=None, rede=False):
    raiz, saida = Path(raiz), Path(saida)
    versao = selo(raiz)["VERSAO"]
    if not partes(BASE) <= partes(bundle) <= partes(programa) < partes(versao):
        raise ValueError("Check the program and package versions of the target "
                         "computer.")
    atual, _ = plano(raiz)
    if json.loads((raiz / "_requisitos.json").read_text(encoding="utf-8-sig"))["impressao"] != atual["impressao"]:
        raise ValueError("The SETUP does not match the requirements.")
    origem = raiz.parent
    indice = caminho(origem, INDICE).read_bytes()
    dados = json.loads(indice)
    lista = dados["files"]
    if (dados.get("schema") != 1 or not MINIMOS.issubset(lista) or INDICE in lista
            or len(set(n.casefold() for n in lista)) != len(lista) or not all(map(publico, lista))):
        raise ValueError("The SETUP index is not valid.")
    nome = "LOCAL_SUITE_PATCH_base9.0_v" + versao
    saida.mkdir(parents=True, exist_ok=True)
    final = saida / nome
    if final.exists():
        raise FileExistsError("Choose another folder. This patch already exists.")
    with tempfile.TemporaryDirectory(dir=saida, prefix=".preparo-") as tmp:
        pasta = Path(tmp) / nome
        pasta.mkdir()
        zipado = pasta / (nome + ".zip")
        print("SETUP v%s for base 9.0. %d public files." % (versao, len(lista)), flush=True)
        with ZipFile(zipado, "x", ZIP_DEFLATED) as z:
            for rel, sha in lista.items():
                conteudo = caminho(origem, rel).read_bytes()
                if hashlib.sha256(conteudo).hexdigest() != sha:
                    raise ValueError("The SETUP was changed after it was published. " + rel)
                z.writestr(rel, conteudo)
            z.writestr(INDICE, indice)
        with ZipFile(zipado) as z:
            validar_indice(z)
            if z.testzip() or zipado.stat().st_size > 256 * 1024**2:
                raise ValueError("The ZIP did not pass the check.")
        if APROVADOS:
            materializar(raiz, pasta / "patch", APROVADOS, cache=cache, rede=rede, objetos=True)
        (pasta / "SHA256.txt").write_text(assinatura(zipado) + "  " + zipado.name + "\n", encoding="ascii")
        pasta.rename(final)
    return final / zipado.name


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    p = argparse.ArgumentParser()
    p.add_argument("--saida", type=Path)
    p.add_argument("--programa")
    p.add_argument("--bundle")
    p.add_argument("--estacao", type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--rede", action="store_true")
    p.add_argument("--indexar", type=Path, help="Indexar o SETUP público antes de assinar a release.")
    args = p.parse_args()
    raiz = Path(__file__).resolve().parents[1]
    if args.indexar:
        indexar(args.indexar)
    elif args.estacao:
        if not APROVADOS:
            return 3
        import requisitos
        try:
            validar_estacao(raiz, args.estacao, requisitos.ler(args.estacao), requisitos.calcular(raiz))
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            return 3
        faltam = faltantes(args.estacao)
        if faltam and not args.rede and not (args.cache and args.cache.is_dir()):
            return 5
        materializar(raiz, args.estacao, faltam, cache=args.cache, rede=args.rede)
        if faltantes(args.estacao):
            raise ValueError("Additional components are still pending.")
    else:
        print(montar(raiz, args.saida, args.programa, args.bundle, cache=args.cache, rede=args.rede))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(str(exc))
        raise SystemExit(2)
