# -*- coding: utf-8 -*-
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parent.parent

DESTINO = "deploy"

def _raiz_destino(projeto=None):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import destino_de_entrega
    return destino_de_entrega.raiz_de_entrega(projeto, de=RAIZ)[0]

CATALOGO = RAIZ / "packager" / "catalogo.json"


def tamanho_do_pacote():
    import json
    try:
        p = json.loads(CATALOGO.read_text(encoding="utf-8"))["pacote"]
        return float(p["pacote_gib"]), float(p["disco_gib"])
    except Exception as e:
        raise SystemExit(
            u"PAREI: o catalogo.json nao trouxe o bloco `pacote` (%s: %s).\n"
            u"Rode  python build/gerar_catalogo.py  e empacote de novo."
            % (type(e).__name__, e))


def texto_do_tamanho(gib):
    return u"%.0f" % gib

PASTAS = [
    ("packager", "packager"),
    ("app", "app"),
    ("build", "build"),
    ("tools", "tools"),
    ("installer", "installer"),
]
ARQUIVOS = [
    "LICENSE", "NOTICE",
]

FORA = {"__pycache__", ".venv", "_montagem", "_descarte", "calibracao",
        "_radai_dados", ".git", "node_modules", "modelos", "ts_weights",
        "registro", "cache_tasks", "ajudas-locais"}
FORA_EXT = {".pyc", ".pyo", ".log", ".zip", ".tar", ".whl", ".dcm", ".pth", ".pt", ".ckpt",
            ".pb", ".safetensors", ".onnx", ".gguf", ".keras", ".tflite", ".h5", ".bin"}
# GUARDA: o preparo da porta (npm, esbuild) gera app/porta/porta.js na oficina;
# a estacao recebe o porta.js pronto e nunca monta a porta.
FORA_PREFIXOS = ("build/porta/",)


def ler_entrega():
    p = RAIZ / "entrega.txt"
    if not p.is_file():
        raise SystemExit(u"PAREI: nao achei %s, que declara PROJETO e VERSAO." % p)
    txt = io.open(p, encoding="utf-8-sig").read()
    d = {}
    for linha in txt.splitlines():
        m = re.match(r"^\s*([A-Z_]+)\s*=\s*(.+?)\s*$", linha)
        if m:
            d[m.group(1)] = m.group(2)
    for k in ("PROJETO", "VERSAO"):
        if not d.get(k):
            raise SystemExit(u"PAREI: `%s` nao esta em entrega.txt." % k)
    return d["PROJETO"], d["VERSAO"], d.get("PRODUTO") or d["PROJETO"]


def ler_bundle_minimo(versao):
    p = RAIZ / "entrega.txt"
    m = None
    for linha in io.open(p, encoding="utf-8-sig").read().splitlines():
        r = re.match(r"^\s*BUNDLE_MINIMO\s*=\s*(.+?)\s*$", linha)
        if r:
            m = r.group(1)
    if not m or not re.match(r"^\d+(\.\d+)*$", m):
        raise SystemExit(u"PAREI: `BUNDLE_MINIMO` falta no entrega.txt, ou nao "
                         u"e' so' digito e ponto (%r). A aba 0 do instalador "
                         u"mostra esse numero, e o modo 3 o cumpre." % m)

    def _n(v):
        return ([int(x) if x.isdigit() else 0 for x in v.split(u".")]
                + [0, 0, 0, 0])[:4]
    if _n(m) > _n(versao):
        raise SystemExit(u"PAREI: BUNDLE_MINIMO=%s e' maior que VERSAO=%s -- "
                         u"este instalador recusaria o pacote da propria "
                         u"versao." % (m, versao))
    return m


ARQUIVOS_DA_ESTACAO = {
    "licencas_componentes.json",
    "radai_watcher.config", "nomes_proprios.json", "protocolos_proprios.json", "protocolos_neuro.json",
    ".personalizacoes-pendentes.json", ".suite-config-pendente.json",
    ".suite-config-anterior.json", "local-suite-dicas-vistas.json",
    "local-suite-falas-vistas.json", "local-suite-novidades-vista.json",
}


FORA_NOMES = ARQUIVOS_DA_ESTACAO | {"INSTALL_LOG.txt", "UNINSTALL_LOG.txt",
              "preparar_log.txt", "verify_log.txt"}


def entra(caminho):
    caminho = Path(caminho)
    partes = set(caminho.parts)
    normalizadas = {p.casefold() for p in partes}
    if 'ajudas-locais' in normalizadas:
        return False
    if 'fast_previews' in normalizadas:
        return False
    if "ajuda-tasks" in partes and Path(caminho).name in (
            "costelas-modelos.png", "costelas-complemento.png", "da-rocards.png", "pulmoes.png"):
        return False
    if any(p.casefold() in {"registro", "plugins", "rocards"} for p in partes):
        return False
    if partes & FORA:
        return False
    if Path(caminho).name.startswith("variables.data-") or Path(caminho).name == "variables.index":
        return False
    if Path(caminho).name in FORA_NOMES or Path(caminho).name.lower() in ARQUIVOS_DA_ESTACAO:
        return False
    return Path(caminho).suffix.lower() not in FORA_EXT


def conferir_sem_phi(itens):
    suspeitos = [n for n, _ in itens
                 if n.lower().endswith((".dcm", ".dicom", ".ima", ".npz", ".npy",
                                        ".nii", ".nii.gz", ".nrrd"))]
    if suspeitos:
        raise SystemExit(
            u"PAREI: achei %d arquivo(s) que parecem imagem ou mascara de "
            u"paciente na montagem:\n  %s\n\n"
            u"Nenhum pacote sai com imagem de paciente dentro."
            % (len(suspeitos), "\n  ".join(suspeitos[:5])))
    for nome, caminho in itens:
        n = Path(nome).name.lower()
        if n in ARQUIVOS_DA_ESTACAO or n in ("chave_nvidia.txt", ".env", "secrets.json",
                 "_pseudonimo.chave", "radai_watcher.config"):
            raise SystemExit(
                u"PAREI: `%s` nao pode entrar num pacote.\n\n"
                u"  chave, segredo ou configuracao do operador -- ver `FORA` "
                u"e `FORA_NOMES`." % nome)
        if "registro/casos/" in nome.replace("\\", "/"):
            raise SystemExit(
                u"PAREI: `%s` e' registro de caso desta maquina.\n\n"
                u"  O acervo do operador nao viaja no instalador." % nome)


def _mesma_pasta(a, b):
    return (os.path.normcase(os.path.realpath(str(a)))
            == os.path.normcase(os.path.realpath(str(b))))


def versionados(raiz=None):
    raiz = Path(raiz or RAIZ)
    try:
        topo = subprocess.run(["git", "-C", str(raiz), "rev-parse",
                               "--show-toplevel"],
                              capture_output=True, timeout=60)
        # GUARDA: pasta que nao e a raiz do proprio repositorio (o app baixado da trava, extraido dentro de outro) responderia "nada versionado".
        if topo.returncode != 0 or not _mesma_pasta(
                topo.stdout.decode("utf-8", "replace").strip() or "\0", raiz):
            return None
        r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z"],
                           capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return set(p for p in r.stdout.decode("utf-8", "replace").split("\0") if p)


def baixado_da_trava(pasta):
    base = os.environ.get("RADAI_COMPONENTES_DIR", "").strip()
    if not base:
        return False
    try:
        return os.path.commonpath([os.path.realpath(base),
                                   os.path.realpath(str(pasta))]) \
            == os.path.realpath(base)
    except ValueError:
        return False


def conferir_versionados(itens, raiz=None, conhecidos=None):
    raiz = Path(raiz or RAIZ)
    conhecidos = versionados(raiz) if conhecidos is None else conhecidos
    if conhecidos is None:
        print(u"  (fora de um repositorio Git: a conferencia do versionado nao roda)")
        return
    fora = []
    for nome, cheio in itens:
        try:
            rel = Path(cheio).resolve().relative_to(raiz.resolve()).as_posix()
        except ValueError:
            fora.append(nome)
            continue
        if rel not in conhecidos:
            fora.append(nome)
    if fora:
        raise SystemExit(
            u"PAREI: %d arquivo(s) que o Git nao conhece entrariam no instalador:\n"
            u"  %s\n\nVersione, ou tire da oficina." % (len(fora), "\n  ".join(fora[:8])))


def conferir_arvore_baixada(pasta, nome, trava=None):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import baixar_componentes as B
    try:
        lista = B.ler_trava(trava or B.TRAVA)
    except (B.Parei, OSError, ValueError) as e:
        raise SystemExit(u"PAREI: %s" % e)
    esperada = next((c.get("arvore_sha256") for c in lista
                     if c.get("nome") == nome), None)
    if not esperada:
        raise SystemExit(
            u"PAREI: %s veio da pasta baixada (%s), e a trava nao traz a "
            u"arvore dele: escreva-a com  python build/baixar_componentes.py "
            u"--travar <tag>" % (nome, pasta))
    medida = B.arvore_sha256(str(pasta))
    if medida != esperada:
        raise SystemExit(
            u"PAREI: a arvore de %s em %s (%s) nao e a da trava (%s): a pasta "
            u"mudou depois do download. Baixe de novo "
            u"(build/baixar_componentes.py) sem mexer nela."
            % (nome, pasta, medida[:12], esperada[:12]))
    return medida


def componentes_que_faltam(achados, trava=None):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import baixar_componentes as B
    try:
        lista = B.ler_trava(trava or B.TRAVA)
    except (B.Parei, OSError, ValueError) as e:
        raise SystemExit(u"PAREI: %s" % e)
    achados = set(achados)
    return sorted(c.get("nome") for c in lista if c.get("nome") not in achados)


def componentes_integrados(raiz, trava=None):
    caminho = Path(trava) if trava else Path(raiz) / "build" / "componentes.lock.json"
    if not caminho.is_file():
        return set()
    dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    return {nome for item in dados["componentes"]
            for nome in item.get("arquivos_integrados", ())}


def coletar_componentes(ja, suite=None, trava=None):
    sys.path.insert(0, str(RAIZ / "tools"))
    import _componentes
    integrados = componentes_integrados(suite or RAIZ, trava)
    if integrados:
        ausentes = sorted(integrados.difference(ja))
        if ausentes:
            raise SystemExit("Componentes ausentes da montagem: " + ", ".join(ausentes))
        return []
    itens = []
    achados = []
    for pasta, dados in _componentes.componentes(str(suite or RAIZ)):
        if dados.get("nome") == "RECON_3D":
            ausentes_recon = [nome for nome in ("radai_projection.py", "radai_projection_bone.py")
                              if not (Path(pasta) / "app" / nome).is_file()]
            if ausentes_recon:
                raise SystemExit(
                    u"PAREI: RECON_3D incompativel com a base 8.10 sem Nidus: "
                    u"faltam %s. O pin publico v8.9 ainda nao contem esses helpers. "
                    u"Use a arvore adaptada pelos patches privados do Neuro RT "
                    u"antes de empacotar; nao altere tag/hash publico por inferencia."
                    % u", ".join("app/" + nome for nome in ausentes_recon))
        achados.append(dados.get("nome"))
        deste = []
        for sub in ("app", "tools"):
            base = Path(pasta) / sub
            if not base.is_dir():
                continue
            for raiz, dirs, arqs in os.walk(base):
                dirs[:] = [d for d in dirs if d not in FORA]
                for a in sorted(arqs):
                    cheio = Path(raiz) / a
                    rel = cheio.relative_to(base)
                    if not entra(rel):
                        continue
                    nome = "%s/%s" % (sub, rel.as_posix())
                    if nome in ja:
                        raise SystemExit(
                            u"PAREI: `%s` existe na Suite e em %s."
                            % (nome, dados.get("nome")))
                    ja.add(nome)
                    deste.append((nome, str(cheio)))
        if baixado_da_trava(pasta) and versionados(pasta) is None:
            medida = conferir_arvore_baixada(pasta, dados.get("nome"), trava)
            print(u"  %s: baixado da trava, com a arvore conferida de novo "
                  u"(%s); sem Git proprio, a conferencia do versionado nao "
                  u"se aplica" % (dados.get("nome"), medida[:12]))
        else:
            conferir_versionados(deste, raiz=pasta)
        itens += deste
    faltam = componentes_que_faltam(achados, trava)
    if faltam:
        raise SystemExit(
            u"PAREI: o instalador sairia sem %s. Clone os repositorios dos "
            u"apps da base como pastas irmas do local-suite (ou aponte "
            u"RADAI_COMPONENTES_DIR para a pasta que os tem), ou monte com "
            u"--dos-repositorios." % u", ".join(faltam))
    return itens


def coletar():
    from galeria_publica import catalogo
    catalogo(RAIZ / 'app' / 'data')
    itens = []
    for origem, dentro in PASTAS:
        base = RAIZ / origem
        if not base.is_dir():
            raise SystemExit(u"PAREI: falta a pasta `%s`." % origem)
        for raiz, dirs, arqs in os.walk(base):
            dirs[:] = [d for d in dirs if d not in FORA]
            for a in sorted(arqs):
                cheio = Path(raiz) / a
                rel = cheio.relative_to(base)
                if not entra(rel):
                    continue
                nome = "%s/%s" % (dentro, rel.as_posix())
                if nome.startswith(FORA_PREFIXOS):
                    continue
                itens.append((nome, str(cheio)))
    conferir_versionados(itens)
    itens += coletar_componentes(set(n for n, _ in itens))
    import _componentes
    for a in ARQUIVOS:
        p = Path(_componentes.fonte(a, str(RAIZ)))
        if not p.is_file():
            raise SystemExit(
                u"PAREI: falta `%s`. LICENSE e NOTICE sao condicao da "
                u"Apache-2.0, e os tres empacotadores abortam sem eles." % a)
        itens.append((a, str(p)))
    for nome in ("PLUGIN_INSTALL.ps1", "TERMOS_SUITE.ps1"):
        destino = "app/maintenance/" + nome
        if not any(rel == destino for rel, _ in itens):
            itens.append((destino, str(RAIZ / "packager" / nome)))
    import forge_fonte
    if not any(rel.startswith("app/forge/") for rel, _ in itens):
        itens += [("app/forge/" + rel, str(p)) for rel, p in forge_fonte.itens(RAIZ)]
    return sorted(itens)


_MARCA_INICIADOR = rb'(?m)^set "RADAI_SETUP_VERSION=([0-9]+(?:\.[0-9]+)*)"\r?$'


def carimbar_iniciador(modelo, versao):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", versao):
        raise ValueError("Versão da entrega inválida.")
    marcas = list(re.finditer(_MARCA_INICIADOR, modelo))
    if len(marcas) != 1:
        raise ValueError("O iniciador deve ter exatamente um carimbo de versão.")
    inicio, fim = marcas[0].span(1)
    return modelo[:inicio] + versao.encode("ascii") + modelo[fim:]


def conferir_iniciadores(arquivo, entrega):
    versoes = re.findall(r"(?m)^VERSAO=([0-9]+(?:\.[0-9]+)*)\r?$", entrega)
    if len(versoes) != 1 or re.findall(r"(?m)^PROJETO=([^\r\n]+)", entrega) != ["LOCAL_SUITE"]:
        raise ValueError("Identidade da entrega inválida.")
    raiz = arquivo.read("START_HERE_TO_INSTALL_LOCAL_SUITE.cmd")
    interno = arquivo.read("programa/packager/START_HERE.cmd")
    if raiz != interno or raiz != carimbar_iniciador(raiz, versoes[0]):
        raise ValueError("START HERE não corresponde à versão de entrega.txt.")


def main():
    projeto, versao, produto = ler_entrega()
    bundle_minimo = ler_bundle_minimo(versao)
    raiz_destino = _raiz_destino(projeto)
    saida_dir = raiz_destino / projeto / ("v" + versao)
    saida = saida_dir / ("%s_SETUP_v%s.zip" % (produto, versao))
    pasta_fixo = raiz_destino / projeto / "latest"
    fixo = pasta_fixo / ("%s_SETUP_LATEST.zip" % produto)

    print(u"  %s v%s" % (projeto, versao))
    print(u"  destino: %s  (%s)" % (saida_dir, DESTINO))
    pacote_gib, disco_gib = tamanho_do_pacote()
    tam_txt = texto_do_tamanho(pacote_gib)
    print(u"  pacote completo: ~%s GB (disco para preparar: %.0f GB)"
          % (tam_txt, disco_gib))

    itens = coletar()
    conferir_sem_phi(itens)
    bytes_ = sum(os.path.getsize(c) for _, c in itens)
    print(u"  %d arquivos, %.1f MB antes de comprimir" % (len(itens), bytes_ / 1e6))

    saida_dir.mkdir(parents=True, exist_ok=True)
    tmp = str(saida) + ".parcial"
    de = RAIZ / "packager" / "START_HERE.cmd"
    if not de.is_file():
        raise SystemExit("falta packager/START_HERE.cmd")
    iniciador = carimbar_iniciador(de.read_bytes(), versao)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for nome, caminho in itens:
            if nome == "packager/START_HERE.cmd":
                z.writestr("programa/" + nome, iniciador)
            else:
                z.write(caminho, "programa/" + nome)
        sys.path.insert(0, str(RAIZ / "build"))
        import carimbo
        _entrega_txt = (carimbo.texto(projeto, versao, produto, RAIZ) +
                        u"BUNDLE_MINIMO=%s\n" % bundle_minimo)
        z.writestr("programa/entrega.txt", _entrega_txt)
        if "programa/_requisitos.json" not in z.namelist():
            import requisitos
            assinatura = dict(requisitos.calcular(RAIZ), versao=versao)
            z.writestr("programa/_requisitos.json", json.dumps(assinatura, sort_keys=True))
        z.writestr("programa/VERSION.txt",
                   carimbo.version_txt(projeto, versao, produto, RAIZ))
        _aviso = carimbo.aviso_de_arvore_suja(_entrega_txt)
        if _aviso:
            print(u"  " + _aviso)
        z.writestr("START_HERE_TO_INSTALL_LOCAL_SUITE.cmd", iniciador)
        z.writestr("programa/PACKAGE_SIZE.txt", (tam_txt + u"\r\n").encode("ascii"))
        z.writestr("README.txt", LEIA_ME % {"projeto": projeto,
                                    "versao": versao,
                                    "tamanho": tam_txt,
                                    "disco": u"%.0f" % disco_gib})

    import patch_bundle
    patch_bundle.indexar(tmp)
    conferir_montado(tmp, bundle_minimo)
    # GUARDA: o nome oficial e o LATEST (o asset da release) so recebem o .zip ja conferido.
    if os.path.exists(saida):
        os.unlink(saida)
    os.replace(tmp, saida)
    pasta_fixo.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(saida), str(fixo))

    tam = os.path.getsize(saida)

    try:
        alvo = saida_dir.parent / "README.txt"
        texto = LEIA_ME_PASTA % {"projeto": projeto, "versao": versao,
                                 "pacote": saida.name,
                                 "mb": u"%.1f MB" % (tam / 1e6)}
        io.open(str(alvo), "w", encoding="ascii",
                newline="\r\n").write(texto)
        print(u"  LEIA-ME.txt da pasta reescrito (%s)" % alvo)
    except Exception as e:
        print(u"  AVISO: nao consegui reescrever o LEIA-ME.txt (%s: %s)"
              % (type(e).__name__, e))

    print(u"\n  PRONTO: %s" % saida)
    print(u"  %.1f MB" % (tam / 1e6))
    print(u"\n  (o pacote completo mede ~%s GB na maquina de quem instala;"
          u" este e %.0fx menor, e os pesos nascem la)"
          % (tam_txt, pacote_gib * 1073741824.0 / max(tam, 1.0)))
    return 0


def conferir_versoes_da_capa(arquivo):
    from gerar_plugin_seeds import minimum_offline_bundle_version

    catalogo = json.loads(arquivo.read("programa/packager/plugin-options.json"))["plugins"]
    codigo = ast.parse(arquivo.read("programa/app/radai_plugin_seeds.py"))
    atribuicoes = [no.value for no in codigo.body if isinstance(no, ast.Assign)
                   and any(isinstance(alvo, ast.Name) and alvo.id == "SEEDS" for alvo in no.targets)]
    if len(atribuicoes) != 1:
        raise ValueError("Inventário de códigos dos plugins ausente ou ambíguo.")
    seeds = ast.literal_eval(atribuicoes[0])
    for plugin in ("neuro-rt",):
        seed = seeds[plugin]
        minimo = minimum_offline_bundle_version(plugin, seed)
        if (catalogo[plugin]["code_version"], catalogo[plugin]["minimum_offline_bundle_version"]) != (seed["version"], minimo):
            raise ValueError(f"{plugin}: as versões da capa divergem do código e da receita no SETUP.")


_DA_CASA = re.compile(r"(?:radai|forge)_\w+")


def modulos_que_faltam(fontes):
    """Módulo da casa importado, ou chamado como arquivo, por um .py do pacote sem ir no pacote. `fontes` é {nome: conteúdo}.

    Dispensa citar cada módulo novo na lista de obrigatórios: basta que alguém do pacote o use.
    """
    vao = {n.rsplit("/", 1)[-1][:-3] for n in fontes}
    faltam = {}
    for nome, conteudo in fontes.items():
        for no in ast.walk(ast.parse(conteudo, nome)):
            if isinstance(no, ast.Import):
                usados = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom):
                usados = [no.module or ""]
            elif isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value.endswith(".py"):
                usados = [no.value[:-3]]
            else:
                continue
            for usado in (u.split(".")[0] for u in usados):
                if _DA_CASA.fullmatch(usado) and usado not in vao:
                    faltam.setdefault(usado, nome)
    return ["%s.py (usado por %s)" % par for par in sorted(faltam.items())]


def conferir_montado(caminho, bundle_minimo):
    try:
        with zipfile.ZipFile(caminho) as _z:
            _ruim = _z.testzip()
            conferir_versoes_da_capa(_z)
            _originais = set(_z.namelist())
            if "programa/build/patch_bundle.py" in _originais:
                import patch_bundle
                patch_bundle.validar_indice(_z)
            _n = {n[len("programa/"):] if n.startswith("programa/") else n
                  for n in _originais}
            if any(not entra(n) for n in _originais):
                raise ValueError("O instalador público contém um peso de terceiros ou arquivo de estação.")
            pasta = RAIZ / 'app' / 'data' / 'fast_previews'
            fonte = 'programa/app/data/fast_preview_sources.json'
            if _z.read(fonte) != (pasta.parent / 'fast_preview_sources.json').read_bytes():
                raise ValueError('O SETUP não conserva a procedência das imagens públicas.')
            _raiz = {n for n in _originais if "/" not in n.rstrip("/")}
            if _raiz != {"README.txt", "START_HERE_TO_INSTALL_LOCAL_SUITE.cmd"}:
                raise ValueError("a raiz deve conter apenas README.txt e START_HERE_TO_INSTALL_LOCAL_SUITE.cmd")
            _fontes = {n: _z.read(n) for n in _originais if n.startswith("programa/app/") and n.endswith(".py")}
            _creditos = "programa/app/data/ajuda-tasks/fontes.json"
            _figuras = json.loads(_z.read(_creditos)) if _creditos in _originais else {}
            _paginas = "programa/app/data/novidades.json"
            _versoes = json.loads(_z.read(_paginas))["versoes"] if _paginas in _originais else []
            _ent = (_z.read("programa/entrega.txt").decode("utf-8", "replace")
                    if "entrega.txt" in _n else u"")
            conferir_iniciadores(_z, _ent)
    except Exception as e:
        raise SystemExit(u"PAREI: nao consegui montar o pacote do "
                         u"preparador — o .zip nao abre (%s: %s)"
                         % (type(e).__name__, e))
    if _ruim:
        raise SystemExit(u"PAREI: nao consegui montar o pacote do preparador "
                         u"— `%s` esta corrompido dentro do .zip." % _ruim)
    _faltam = [x for x in ("START_HERE_TO_INSTALL_LOCAL_SUITE.cmd", "entrega.txt",
                           "LICENSE", "NOTICE", "PACKAGE_SIZE.txt",
                           "build/requisitos.py", "build/patch_bundle.py", "build/galeria_publica.py", "build/novidades_pacote.py", "app/radai_tasks.py",
                           "app/radai_models.py", "app/radai_validar_pesos_instalacao.py",
                           "app/radai_batch.py", "app/radai_patch_adicional.py", "app/radai_patch_tela.py", "app/radai_prv_da.py", "app/prv_lad_coronary/da_sulco.py", "app/prv_lad_coronary/canonico.py",
                           "app/prv_lad_coronary/LICENSE", "app/radai_forge.py", "app/forge/forge_servidor.py",
                           "app/forge/web/index.html", "build/forge_fonte.py", "app/radai_plugins_ui.py",
                           "app/radai_pos_filho.py", "app/radai_rotas.py",
                           "app/radai_roteiro.py", "app/data/dicas-suite.json", "app/data/falas-suite.json",
                           "app/radai_lado.py", "app/radai_registro.py", "app/radai_registro_i18n.py",
                           "app/radai_linfonodo.py", "app/radai_image_escala.py",
                           "app/radai_copiloto.py", "app/radai_copiloto_ui.py", "app/radai_pelve.py",
                           "app/radai_pelve_patch.py", "app/data/pelve-fontes.json", "app/radai_neuro_rodar.py",
                           "app/radai_neuro_rodar_i18n.py",
                           "app/radai_pelve_compor.py", "app/radai_pelve_inferir.py", "app/data/pelve-regras.json",
                           "app/radai_pelve_exec.py", "app/radai_pelve_cadeias.py", "app/radai_assoalho.py",
                           "app/radai_pelve_reto.py", "app/radai_pelve_loja.py", "app/radai_anel.py",
                           "app/radai_vertebras.py", "app/radai_esofago.py", "app/radai_constritores.py",
                           "app/radai_vasos.py", "app/radai_vasos_rm.py", "app/radai_lesao_rm.py",
                           "app/radai_recon3d_lesoes.py",
                           "app/radai_reto_limite.py",
                           "app/radai_pelve_margem.py", "app/radai_pelve_contorno.py", "app/radai_pelve_soma.py",
                           "app/radai_alisa3d.py", "app/radai_deformar.py", "app/radai_lung_motor.py",
                           "app/radai_estudo_cardiaco.py", "app/radai_estudo_export.py",
                           "app/radai_estudo_formato.py", "app/radai_estudo.py", "app/radai_estudo_indice.py",
                           "app/radai_estudo_i18n.py", "app/radai_estudo_ui.py",
                           "app/radai_estudo_pagina.py", "app/radai_estudo_rodar_i18n.py",
                           "app/radai_estudo_modos.py", "app/radai_guarda.py", "app/radai_rodadas.py",
                           "app/radai_watcher_tela.py", "app/radai_entrega_pronta.py", "app/radai_corrigidas.py", "app/radai_lung_cine.py", "app/radai_lung_itv.py",
                           "app/radai_lung_4d_ui.py",
                           "app/radai_axila.py", "app/radai_axila_mapa.py", "app/radai_axila_vizinhas.py", "app/radai_axila_niveis.py",
                           "app/radai_axila_iv.py", "app/radai_axila_mamaria.py", "app/radai_musculos_ombro.py",
                           "app/radai_quiasma.py", "app/radai_via_optica.py", "app/data/sela-modelo.json",
                           "app/data/roteiro-suite.js", "app/data/roteiro-suite.css", "app/data/puxar.js",
                           "app/data/guias-telas.json", "app/data/guias-telas-linguas.json", "app/data/guia-avatar.webp", "app/data/guia-atualizar.webp",
                           "app/data/guia-boas-vindas.webp", "app/data/guia-dicas.webp",
                           "app/radai_novidades.py", "app/data/novidades-suite.js", "app/data/novidades-suite.css",
                           "app/data/novidades.json", "app/data/novidades/fontes.json",
                           "app/radai_fast_config.py", "app/radai_fast_ui.py", "app/radai_fast_i18n.py",
                           "packager/PACOTES_PORTATEIS.ps1", "packager/BUNDLES_ESTACAO.ps1", "build/pacotes_portateis.py", "build/atualizar_carga_offline.py",
                           "build/pesos_ct_offline.py",
                           "app/radai_biblioteca_i18n.py", "app/radai_catalogo_nomes_i18n.py",
                           "app/radai_catalogo_licencas_i18n.py", "app/radai_catalogo_notas_i18n.py",
                           "app/data/licencas_suite.json", "app/data/termos_instalador.json", "app/data/ajuda-tasks/fontes.json",
                           "app/data/ajuda-tasks/LICENSE-TotalSegmentator.txt",
                           "app/data/LICENCA-JHU-MICA.txt", "app/data/LICENCA-MUSCLEMAP.txt",
                           "packager/TERMOS_SUITE.ps1", "build/consentimento_instalador.py",
                           "packager/catalogo.json", "app/maintenance/PLUGIN_INSTALL.ps1",
                           "app/maintenance/consentimento_instalador.py")
               if x not in _n and x.replace("/", "\\") not in _n]
    _faltam += modulos_que_faltam(_fontes)
    _faltam += ["app/data/ajuda-tasks/" + f for f in _figuras
                if not any("app/data/ajuda-tasks/%s.%s" % (f, t) in _n for t in ("webp", "png"))]
    _imagens = {i["imagem"].removeprefix("../") for v in _versoes for i in v["itens"] if i.get("imagem")}
    _faltam += sorted({"app/data/" + ("" if "/" in x else "novidades/") + x for x in _imagens} - _n)
    if _faltam:
        raise SystemExit(u"PAREI: nao consegui montar o pacote do preparador "
                         u"— faltam dentro do .zip: %s" % ", ".join(_faltam))
    if re.findall(r"(?m)^BUNDLE_MINIMO=([^\r\n]+)", _ent) != [bundle_minimo]:
        raise SystemExit(u"PAREI: o entrega.txt de dentro do .zip nao traz "
                         u"BUNDLE_MINIMO=%s -- a aba 0 do instalador cairia no "
                         u"recuo e diria outro numero." % bundle_minimo)


LEIA_ME_PASTA = r"""A ENTREGA DESTE PROJETO E UM ARQUIVO SO, E ELE ESTA EM  v%(versao)s\

    %(pacote)s     ~%(mb)s

Fora daqui so ha latest\, com uma copia de nome fixo do arquivo acima --
ela e o alvo do link da release. Qualquer OUTRO arquivo solto aqui ou
dentro de v%(versao)s\ veio de copia manual.


O QUE E ESSE ARQUIVO, E O QUE ELE NAO E

Ele e o SETUP -- ajuda cada pessoa a montar o proprio build a partir do codigo
aberto, atualiza e desinstala --, e cabe num e-mail. Quem monta e usa responde
pelo build. Nao e software medico.
Ele nao carrega os modelos.

Em latest\ ha uma copia com o nome fixo _SETUP_LATEST.zip. E o MESMO
arquivo, byte a byte: ela existe so para o link da release, que precisa de
um nome que nao mude a cada versao. A versao esta no VERSION.txt, dentro do
pacote -- e nao no nome do arquivo, que e justamente o que o apelido abre mao
de dizer.

Quem carrega os modelos e o BUNDLE -- o tamanho dele esta no
PACKAGE_SIZE.txt, dentro do .zip. O bundle nao e entrega: e o que a maquina
de passagem monta e o que a estacao offline instala, e quem o produz e o
preparador, NA MAQUINA DO SERVICO, na pasta de trabalho que a pessoa
escolheu. O instalador leve cabe num e-mail, e o que ele monta na ponta e
identico.


COMO SE USA

  1. Abra o ZIP no Explorador de Arquivos do Windows.
  2. Abra START_HERE_TO_INSTALL_LOCAL_SUITE.cmd e escolha o idioma.
  3. Escolha instalar ou atualizar, ou preparar um pacote para levar.

Numa maquina que ja tem o Local Suite instalado, o preparador detecta a
instalacao e oferece atualizar (tudo, so o app, ou de um pacote trazido),
montar novo pacote ou desinstalar.

O iniciador reconhece o ZIP aberto pelo Explorer e confere se o arquivo de
origem corresponde a esta versao. Se o gerenciador de arquivos ocultar a
origem, voce pode indicar o ZIP ou extrai-lo e abrir o iniciador na pasta.


QUEM GERA ESTA PASTA

O build\empacotar_instalador.py, do repositorio da Suite. Ele e o unico
empacotador da entrega, e nao aceita caminho digitado: o destino e a conta

    <raiz de entrega> \ PROJETO \ v<VERSAO>

com PROJETO e VERSAO lidos do entrega.txt na raiz do projeto, e a raiz de
entrega achada por build\destino_de_entrega.py (a variavel
RADAI_RAIZ_DEPLOY, ou a politica de entrega do ecossistema). Subir a VERSAO
la e um ato humano -- e o que responde "o que exatamente esta rodando naquela
estacao".


QUAL BUILD ESTA AQUI

O entrega.txt vai DENTRO do .zip, carimbado a cada publicacao com DATA e
BUILD (data + commit curto). O rodape da tela inicial le esse mesmo arquivo.

Ao relatar um defeito, mande a linha do rodape. Ela e a identidade.

E dentro do programa instalado, em Configuracoes > Diagnosticos e Registros,
o Diagnosticar confere em segundos as versoes, os pesos, a GPU, as travas
clinicas e o laudo da pasta dos exames.


IMAGEM DE PACIENTE NAO MORA AQUI

Daqui sai codigo e o instalador leve. Os pesos de modelo nao saem daqui:
eles sao baixados na maquina de passagem, direto da origem.

Se esta pasta sincroniza com a nuvem, nada de paciente pode morar nela.
Serie DICOM, RTSTRUCT real e log com PatientID ficam em C:\RADIOTERAPIA_AI,
fora de toda pasta que sincroniza. E essa separacao fisica que protege o
dado -- nao o .gitignore, que nao tem efeito sobre a nuvem.


A LICENCA DOS MODELOS

O autor nao atribui finalidade medica a suite, que nao e dispositivo
medico. O catalogo apresenta autoria,
finalidade, licencas de codigo e pesos, e fontes de cada componente. O PRV_DA
e codigo da suite (PRV LAD Coronary, Dr. Henrique Braga, Apache-2.0), sem pesos
treinados, sobre as camaras do MOOSE (CC BY 4.0). No JHU pelvico,
a licenca MIT cobre o codigo. A publicacao dos checkpoints nao especifica
licenca separada para os pesos. Os termos originais ficam em:
  https://github.com/JHU-MICA/TwoStepMalePelvicCTSeg/releases/tag/models
A rede de musculos MuscleMap (McKay e outros, MIT, 100 MB) entra para as
drenagens da mama. O texto da licenca vai em data/LICENCA-MUSCLEMAP.txt.

Antes de obter os recursos, revise cada ferramenta. Os modelos opcionais
entram conforme a selecao do operador. Na estacao de destino, o instalador
pede uma decisao propria para instalar ou atualizar.
"""

LEIA_ME = u"""Local Suite %(versao)s

This installer helps you assemble your own build from the open-source code of
Local Suite. Whoever assembles, changes or uses a build answers for it.
This is not medical software; it is code for teaching and research in machine
learning on DICOM images.

  1. Open this ZIP in Windows File Explorer.
  2. Open START_HERE_TO_INSTALL_LOCAL_SUITE.cmd and choose your language.
     You can also start the installer from an extracted folder. If your
     archive program hides the source, select the original ZIP when prompted.
  3. Choose what to do:

     Install / Update app on this machine   checks the installed dependencies.
                                           A compatible installation can update
                                           its code entirely offline. A first
                                           installation or missing dependencies
                                           require internet or a transfer ZIP.
     Offline machine: install from a       checks the complete package (bundle)
     package I brought                     you brought, then shows the terms
                                           and installs; nothing is downloaded
     Build offline packages for the        uses verified local files and fetches
     suite and selected plugins            any missing components
     Uninstall

Every option that swaps the code closes the app first, if it is open, and says
so in the log.

If this network reaches the update mirror but blocks GitHub, where the runtime
and the models come from, the installer stops before changing anything and
points to "Offline machine: install from a package I brought".

The preparer writes the ZIP directly to the selected destination. It checks
components available on this workstation and in the selected cache. A complete
local set can be packaged offline. Internet is needed for missing downloads.
The required space depends on the selection and on temporary files needed
for missing components. The log shows the estimate for each volume.

The public CT effort demonstration downloads with the dependencies and can
travel inside the offline suite package.

Local Suite is not a medical device, and every output is a draft that requires
physician review. When your selection introduces new terms, review them in the
installer and accept once to continue. The reader groups the software and the third-party models and
links to the authors' terms.
The PRV LAD Coronary is suite code (prv-lad-coronary, Dr. Henrique Braga, Apache-2.0) with no
trained weights, built on the MOOSE cardiac chambers (CC BY 4.0).
For the JHU pelvic model, MIT covers the code. The checkpoint release does
not state a separate weight licence. See the authors' terms:
  https://github.com/JHU-MICA/TwoStepMalePelvicCTSeg/releases/tag/models
The breast drainage levels use the MuscleMap muscle network (McKay et al., MIT, 100 MB).
The licence text is in data/LICENCA-MUSCLEMAP.txt.

Optional tools are included according to your selection. The destination
workstation requires its own operator consent before installing or updating.

If the preparer stops with an error, its log is kept in
%%LOCALAPPDATA%%\\RadioterapiaAI\\logs - the error screen says which file.

Local Suite has no regulatory clearance and no clinical validation. Automated
tests check software function only, not anatomical or clinical accuracy. Every
structure comes out as an UNAPPROVED
SUGGESTION; reviewing and approving remains a medical act, in the planning
system.

The interface is available in twelve languages and opens in English. The Terms
of Use and the licence texts are authoritative in their original language.
"""

def dos_repositorios(argv):
    if "--dos-repositorios" not in argv or componentes_integrados(RAIZ):
        return 0
    sys.path.insert(0, str(RAIZ / "build"))
    import baixar_componentes
    destino = str(RAIZ / "_montagem" / "componentes")
    print(u"  baixando os componentes da trava (build/componentes.lock.json)...")
    try:
        baixar_componentes.baixar_todos(destino, tok=baixar_componentes.token())
    except baixar_componentes.Parei as e:
        print(u"PAREI: %s" % e)
        return 1
    os.environ["RADAI_COMPONENTES_DIR"] = destino
    return 0


if __name__ == "__main__":
    if dos_repositorios(sys.argv[1:]):
        raise SystemExit(1)
    raise SystemExit(main())
