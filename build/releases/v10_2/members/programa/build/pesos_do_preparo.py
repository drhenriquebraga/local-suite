"""Reuso de arquivos do inventário oficial durante o preparo direto da estação."""
from contextlib import ExitStack, contextmanager
from functools import lru_cache
import os
from pathlib import Path
import tempfile
import zipfile

import bundle_portatil


@lru_cache(maxsize=1)
def arquivos_por_modelo():
    por_modelo = {}
    for nome, info in bundle_portatil.catalogo_runtime()["files"].items():
        if not nome.startswith("modelos/"):
            continue
        _, ident, rel = nome.split("/", 2)
        por_modelo.setdefault(ident, {})[rel] = tuple(info[:2])
    return por_modelo


def confere(alvo, tamanho, sha):
    try:
        if alvo.stat().st_size != tamanho:
            return False
        with alvo.open("rb") as leitor:
            return bundle_portatil.digest(leitor) == sha
    except OSError:
        return False


def confere_variante(alvo, rel, info, modelo):
    if confere(alvo, *info):
        return True
    inteiro = bundle_portatil.inteiros().get(info[1])
    if inteiro and confere(alvo, *inteiro):
        return True
    reduzido = (modelo.get("enxuto") or {}).get(rel)
    if reduzido and tuple(reduzido) != info and confere(alvo, *reduzido):
        return True
    publicado = (modelo.get("sha256") or {}).get(rel)
    tamanhos = dict(modelo.get("conteudo") or modelo.get("arquivos") or ())
    return bool(publicado and rel in tamanhos and publicado != info[1]
                and confere(alvo, tamanhos[rel], publicado))


def validar_extraidos(pasta, ident, modelo):
    arquivos = arquivos_por_modelo().get(ident, {})
    dados = {rel: info for rel, info in arquivos.items()
             if not Path(rel).name.startswith("pesos_extraidos")}
    if not dados:
        raise ValueError("O inventário não identifica os arquivos extraídos de " + ident)
    return [rel for rel, info in dados.items() if not confere_variante(pasta/rel, rel, info, modelo)]


def conferir_marcas(pasta, ident, modelo):
    import radai_models
    zips = radai_models.zips_a_extrair(modelo)
    if not zips or modelo.get("conteudo"):
        return
    dados = {rel: info for rel, info in arquivos_por_modelo().get(ident, {}).items()
             if not Path(rel).name.startswith("pesos_extraidos")}
    if not dados:
        return
    if len(zips) == 1:
        grupos = {zips[0]: dados}
    elif ident == "moose":
        grupos = {zip_nome: {rel: info for rel, info in dados.items() if rel.startswith(prefixo)}
                  for zip_nome, prefixo in (("clin_ct_body_composition_05092024.zip", "Dataset778_"),
                                             ("clin_ct_cardiac_ras_21052025.zip", "Dataset888_"))}
    else:
        return
    completos = []
    for zip_nome, arquivos in grupos.items():
        marca = radai_models._marca_do_zip(pasta, zip_nome)
        if arquivos and all(confere_variante(pasta/rel, rel, info, modelo) for rel, info in arquivos.items()):
            completos.append(zip_nome)
            if not marca.exists():
                marca.write_text("Arquivos extraídos conferidos pelo inventário SHA-256.\n", encoding="utf8")
        else:
            marca.unlink(missing_ok=True)
    conjunta = pasta / "pesos_extraidos.txt"
    if len(completos) != len(zips):
        conjunta.unlink(missing_ok=True)
    elif not conjunta.exists():
        conjunta.write_text("Arquivos extraídos conferidos pelo inventário SHA-256.\n", encoding="utf8")


class CacheDoPreparo:
    def __init__(self, ctx):
        self.projeto = ctx.get("projeto", "LOCAL_SUITE")
        self.raiz = Path(ctx["bundle"])
        candidatos = [Path(p) for p in ctx.get("cache_portatil", ())]
        candidatos.extend(Path(p) for p in os.environ.get("LOCAL_SUITE_BUNDLE_CACHE", "").split(os.pathsep) if p)
        raiz_setup = Path(ctx.get("raiz", Path(__file__).resolve().parents[1]))
        candidatos.extend([raiz_setup, raiz_setup.parent, self.raiz.parent,
                           Path(os.environ.get("SystemDrive", "C:") + "/") / "AI_BUNDLES",
                           Path.home() / "Downloads"])
        self.pastas = []
        self.pacotes = []
        for local in dict.fromkeys(candidatos):
            if local.is_file() and local.suffix.lower() == ".zip":
                self.pacotes.append(local)
            elif local.is_dir():
                self.pastas.extend([local, local/self.projeto])
                self.pacotes.extend(sorted(local.glob("*BUNDLE*.zip"), reverse=True))
                self.pacotes.extend(sorted(local.glob(self.projeto + "_v*/*BUNDLE*.zip"), reverse=True))

    def restaurar(self, ident, modelo):
        arquivos = arquivos_por_modelo().get(ident, {})
        return self._restaurar("modelos/" + ident + "/", arquivos, modelo)

    def restaurar_ts(self, item):
        pasta = item["pasta"]
        rows = inventario_ts().get(pasta, {})
        if not rows:
            return 0
        return self._restaurar("ts_weights/" + pasta + "/", rows, {}, grupo_completo=True)

    def _restaurar(self, prefixo, arquivos, modelo, grupo_completo=False):
        faltantes = [(rel, info) for rel, info in arquivos.items()
                     if not confere_variante(self.raiz/(prefixo+rel), rel, info, modelo)]
        if not faltantes:
            return 0
        with ExitStack() as stack:
            zips = []
            for arq in dict.fromkeys(self.pacotes):
                try:
                    zips.append(stack.enter_context(zipfile.ZipFile(arq)))
                except (OSError, zipfile.BadZipFile):
                    continue
            encontrados = []
            for rel, info in faltantes:
                membro = prefixo + rel
                origem = bundle_portatil.verificar_local(membro, info, self.pastas, zips, self.projeto)
                if origem is None:
                    if grupo_completo:
                        return 0
                    continue
                encontrados.append((rel, info, origem))

            for rel, info, origem in sorted(encontrados, key=lambda linha: linha[0].endswith(".pth")):
                alvo = self.raiz/(prefixo+rel)
                alvo.parent.mkdir(parents=True, exist_ok=True)
                leitor = origem[0].open(origem[1]) if isinstance(origem, tuple) else origem.open("rb")
                parcial = None
                try:
                    with leitor, tempfile.NamedTemporaryFile(dir=alvo.parent, delete=False) as saida:
                        parcial = Path(saida.name)
                        sha = bundle_portatil.digest(leitor, saida)
                    if sha != bundle_portatil.identidade(origem, info):
                        raise ValueError("O arquivo do cache mudou durante a leitura: " + rel)
                    os.replace(parcial, alvo)
                finally:
                    if parcial:
                        parcial.unlink(missing_ok=True)
        return len(encontrados)


@lru_cache(maxsize=1)
def inventario_ts():
    por_id = {}
    for nome, info in bundle_portatil.catalogo_runtime()["files"].items():
        if nome.startswith("ts_weights/"):
            _, pasta, rel = nome.split("/", 2)
            por_id.setdefault(pasta, {})[rel] = tuple(info[:2])
    return por_id


ALTERNATIVA_LOCAL = ("Coloque o bundle oficial na pasta Downloads ou selecione "
                     "“Máquina offline: instalar de um pacote que eu trouxe” e escolha seu arquivo BUNDLE.zip.")


def selecionar_download(ident, rel, url):
    import ctypes
    import subprocess
    from urllib.parse import urlsplit

    origem = urlsplit(url)
    if (origem.scheme != "https" or origem.hostname not in {"github.com", "huggingface.co", "zenodo.org"}
            or origem.username or origem.password or origem.query or origem.fragment):
        raise ValueError("Endereço de peso não reconhecido pelo preparo.")
    nome = Path(rel).name
    pergunta = (f"Falta {nome} para {ident}. Abrir a fonte oficial {origem.hostname} "
                "no seu navegador para baixar somente esse arquivo?\n\n"
                "Depois de salvar, selecione o arquivo na próxima janela. "
                "A configuração de conexões e de relatos da estação é preservada.\n\n"
                + ALTERNATIVA_LOCAL)
    if os.name != "nt" or ctypes.windll.user32.MessageBoxW(None, pergunta, "Local Suite", 0x10000 | 0x104) != 6:
        return None
    os.startfile(url)
    codigo = r"""
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$f = New-Object System.Windows.Forms.OpenFileDialog
$f.Title = 'Aguarde o download terminar e selecione o arquivo salvo'
$f.FileName = $env:LOCAL_SUITE_NOME_PESO
$f.InitialDirectory = [Environment]::GetFolderPath('UserProfile') + '\\Downloads'
if ($f.ShowDialog() -eq 'OK') { [Console]::Write($f.FileName) }
$f.Dispose()
"""
    escolha = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", codigo],
                             env=dict(os.environ, LOCAL_SUITE_NOME_PESO=nome),
                             encoding="utf8", capture_output=True, check=True)
    return Path(escolha.stdout) if escolha.stdout else None


class ArquivoParaPreparo:
    """Fornece apenas um arquivo local. O cliente HTTP mantém a guarda normal da estação."""
    def __init__(self, config_estacao):
        self.config = Path(config_estacao)

    def __call__(self, ident, rel, url, esperado, sha, md5):
        import radai_config
        estado = radai_config.envio_externo(self.config)
        if estado is True:
            return None
        if estado is False:
            raise radai_config.EnvioExternoDesligado(ALTERNATIVA_LOCAL + " Para permitir conexões, use Configurações > Geral.")
        if not sha and not md5:
            if ident == "cads_open" and rel == "Dataset556_GC256.zip":

                sha = "a2110a2501de85c3dfc63298fcda1d19fb3b935e6d012692c0d749b97b2c8d1e"
            else:
                info = arquivos_por_modelo().get(ident, {}).get(rel)
                if info and info[0] == esperado:
                    sha = info[1]
        if not sha and not md5:
            raise ValueError("O inventário não autentica esse arquivo. " + ALTERNATIVA_LOCAL)
        arquivo = selecionar_download(ident, rel, url)
        if arquivo is None:
            raise radai_config.EnvioExternoDesligado("Download não autorizado. " + ALTERNATIVA_LOCAL)
        if os.name == "nt" and arquivo.resolve().drive.startswith(os.sep * 2):
            raise ValueError("Selecione um arquivo em disco local.")
        return arquivo, sha, md5


@contextmanager
def fontes_da_estacao(config):
    import radai_models
    anterior = os.environ.get("RADAI_CONFIG")
    os.environ["RADAI_CONFIG"] = str(config)
    token = radai_models.ARQUIVO_LOCAL_DO_PREPARO.set(ArquivoParaPreparo(config))
    try:
        yield
    finally:
        radai_models.ARQUIVO_LOCAL_DO_PREPARO.reset(token)
        if anterior is None:
            os.environ.pop("RADAI_CONFIG", None)
        else:
            os.environ["RADAI_CONFIG"] = anterior


def fonte_ts(config, item, spec):
    import radai_config
    obter = ArquivoParaPreparo(config)
    local = obter("TotalSegmentator", item["zip"], item["url"], spec.get("bytes"), spec.get("sha256"), None)
    if local is not None:
        return local[0]
    radai_config.exigir_envio_externo(config)
    return None
