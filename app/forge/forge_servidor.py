"""The Forge: servidor local para montar coortes, desenhar estruturas e preparar o treino de modelos de contorno.

Serve a interface web e uma API em 127.0.0.1. Código e dados ficam separados: a raiz de dados vem de
configuração (arquivo, variável de ambiente ou argumento), nunca de caminho fixo no código.

Uso: python forge_servidor.py [--config caminho.json] [--porta N] [--abrir]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import functools
import getpass
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

# GUARDA: antes do primeiro import científico. NumPy e SciPy reservam memória por núcleo ao carregar, e o filho herda a escolha.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

VERSAO = "0.5.0"
APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from forge_integridade import (Conflito, atlas_ok, chave_caso, conferir_casos, dentro, licenca_publica,
                               pasta_local, trava, validar_id, raiz_real)

WEB = APP / "web"
DOCS = APP / "docs"
MARGEM_TRABALHO_MM = 25.0
CORPO_MAX = 512 * 1024 * 1024
FOLGA_DO_DESENHO_MM = 15.0
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
         ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".ico": "image/x-icon", ".json": "application/json"}




import forge_anatomia as anatomia
import forge_bancada as bancada
import forge_protocolo as protocolo


def raizes_radioterapia():
    """Raízes RADIOTERAPIA_AI na mesma ordem do instalador da Local Suite."""
    vistas = []
    env = os.environ.get("RADAI_RAIZ_INSTALACAO")
    if env:
        vistas.append(Path(env))
    for letra in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        vistas.append(Path(f"{letra}:\\RADIOTERAPIA_AI"))
    if os.environ.get("LOCALAPPDATA"):
        vistas.append(Path(os.environ["LOCALAPPDATA"]) / "RADIOTERAPIA_AI")
    unicas = []
    for p in vistas:
        try:
            if p.is_dir() and p not in unicas:
                unicas.append(p)
        except OSError:
            continue
    return unicas


def achar_local_suite():
    """A Local Suite é reconhecida pela marca: radai_watcher.py e o Python embarcado lado a lado."""
    for raiz in raizes_radioterapia():
        ls = raiz / "LOCAL_SUITE"
        if (ls / "radai_watcher.py").is_file() and (ls / "python" / "python.exe").is_file():
            return ls
    return None


def nuvem_dos_dados(dados):
    """A pasta da cópia fica escrita ao lado dos dados: quem abre a Forja por outro atalho continua copiando para o mesmo lugar."""
    try:
        pasta = json.loads((Path(dados) / "nuvem.json").read_text(encoding="utf-8"))["pasta"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return pasta if isinstance(pasta, str) else ""


def carregar_config(caminho):
    if caminho is None:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ForgeRT"
        caminho = base / "forge.json"
        if not caminho.is_file() and (base / "editor.json").is_file():
            caminho = base / "editor.json"
    cfg = json.loads(Path(caminho).read_text(encoding="utf-8")) if Path(caminho).is_file() else {}
    dados = os.environ.get("FORGE_DADOS") or cfg.get("dados_forge") or cfg.get("saida")
    if not dados:
        for raiz in raizes_radioterapia():
            if (raiz / "FORGE_RT_DADOS").is_dir():
                dados = str(raiz / "FORGE_RT_DADOS")
                break
    if not dados:
        raise SystemExit("Raiz de dados não encontrada. Informe dados_forge em forge.json ou FORGE_DADOS.")
    # GUARDA: o revisor assina a revisão médica na ficha; sem "revisor" na configuração vale o usuário do Windows,
    # nunca um nome fixo no código.
    return dict(dados=Path(dados), revisor=cfg.get("revisor") or getpass.getuser(), porta=int(cfg.get("porta", 0)),
                config=str(caminho), nuvem=cfg.get("nuvem") or nuvem_dos_dados(dados))




class Recusa(ValueError):
    """Pedido recusado com o código HTTP que a tela deve receber."""

    def __init__(self, texto, codigo):
        super().__init__(texto)
        self.codigo = codigo


def travada(pasta, nome):
    """Se alguém segura a trava agora. Não cria nada quando ela nunca foi usada."""
    if not (Path(pasta) / f".{nome}.lock").is_file():
        return False
    try:
        with trava(pasta, nome, espera=0):
            return False
    except Conflito:
        return True


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


_SHA = {}


def sha_do_arquivo(path):
    """O sha256 lembrado enquanto o arquivo não muda: a lista de casos pergunta o da mesma TC várias vezes."""
    st = os.stat(path)
    marca = (st.st_size, st.st_mtime_ns, st.st_ino)
    guardado = _SHA.get(str(path))
    if not guardado or guardado[0] != marca:
        guardado = _SHA[str(path)] = (marca, sha(path))
    return guardado[1]


def sha_se_houver(path):
    return sha_do_arquivo(path) if path.is_file() else None


def carimbo(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def arvore(pasta):
    """Nome, data e tamanho de cada arquivo de uma pasta e das de dentro. Se nada disso mudou, o que se leu dela continua valendo."""
    achados, faltam = [], [str(pasta)]
    while faltam:
        try:
            with os.scandir(faltam.pop()) as itens:
                for i in itens:
                    # GUARDA: a data da pasta não entra: o Windows a atualiza depois, e a lista seguinte refaria o caso à toa.
                    if i.is_dir():
                        faltam.append(i.path)
                    else:
                        st = i.stat()
                        achados.append((i.path, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return sorted(achados)


def trocar(novo, path, tentativas=10):
    """os.replace com paciência: no Windows a troca falha enquanto o antivírus ou outra leitura segura um dos dois arquivos."""
    for n in range(1, tentativas + 1):
        try:
            return os.replace(novo, path)
        except PermissionError as erro:
            if n == tentativas:
                raise PermissionError(f"Outro programa está usando {Path(path).name}. Tente de novo em alguns segundos.") from erro
            time.sleep(0.05)


EM_ESCRITA = ".em_escrita_"


def gravar_atomico(path, escrever, sufixo=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=EM_ESCRITA, suffix=sufixo or path.suffix)
    os.close(fd)
    try:
        escrever(Path(tmp))
        trocar(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def gravar_json(path, obj):
    gravar_atomico(path, lambda p: p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"), ".json")


def ler_json(path, padrao=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else padrao


def arquivo_revisao(proj):
    """Nome da máscara revisada pelo nome da camada editável (ex.: PRV_DA_revisada.nii.gz)."""
    import unicodedata
    nome = proj.get("camada_editavel", {}).get("nome", "Estrutura")
    nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return "revisao/" + (re.sub(r"[^A-Za-z0-9]+", "_", nome).strip("_") or "Estrutura") + "_revisada.nii.gz"


def autoria_da_partida(pasta, rel):
    """A ficha ao lado do rascunho cujo campo 'arquivo' é o próprio rascunho; senão, a ficha.json da pasta."""
    if not rel:
        return None
    arq = pasta / rel
    for ficha in sorted(arq.parent.glob("ficha*.json")):
        d = ler_json(ficha, {})
        if d.get("arquivo") == arq.name and d.get("autoria"):
            return d["autoria"]
    return ler_json(arq.parent / "ficha.json", {}).get("autoria")


def slug(texto):
    import unicodedata
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40] or "projeto"


def nome_de_arquivo(texto):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_-]+", "_", t).strip("_")[:60] or "Estrutura"


CORES = ["#ff9f43", "#5b8cff", "#ff6b81", "#feca57", "#a29bfe", "#48dbfb", "#e056fd", "#1dd1a1", "#ff7f50", "#7bed9f"]




_INDICE = {}
_INDICE_LOCK = threading.Lock()


def indice(dados):
    """O índice do acervo, relido só quando o arquivo muda."""
    arq = Path(dados) / "acervo" / "indice.json"
    try:
        stat = arq.stat()
        mtime = (stat.st_mtime_ns, stat.st_ino, stat.st_size)
    except OSError:
        return {"imagens": [], "acervos": {}}
    with _INDICE_LOCK:
        if _INDICE.get("arq") != str(arq) or _INDICE.get("mtime") != mtime:
            d = json.loads(arq.read_text(encoding="utf-8"))
            d["reservados"] = sorted({i["grupo"] for i in d.get("imagens", []) if i.get("grupo") and
                                str(i.get("divisao") or "").lower() not in ("", "treino", "train", "training", "tr")})
            _INDICE.update(arq=str(arq), mtime=mtime, dados=d, mapa={(i["acervo"], i["id"]): i for i in d.get("imagens", [])})
        return _INDICE["dados"]


def item_do_indice(dados, aid, cid):
    if not indice(dados).get("imagens"):
        return None
    return _INDICE.get("mapa", {}).get((aid, cid))


def caminho_imagem(dados, ac, cid):
    if ac.get("formato") == "nnunet":
        item = item_do_indice(dados, ac["id"], cid)
        if not item:
            raise ValueError(f"{cid} fora do índice do acervo {ac['id']}.")
        return dentro(ac["raiz"], item["arquivo_imagem"])
    return dentro(ac["raiz"], ac["tc"].format(id=validar_id(cid)))


def pasta_do_caso_no_acervo(ac, cid):
    if ac.get("formato") == "nnunet":
        return Path(ac["raiz"])
    return dentro(ac["raiz"], ac.get("pasta_caso", "{id}").format(id=validar_id(cid)))


def relacoes(estruturas):
    """(ancestrais de cada valor, pares que podem se cobrir), pelas declarações dentro_de e sobrepoe do projeto."""
    valor = {e["id"]: int(e["valor"]) for e in estruturas}
    pai = {valor[e["id"]]: valor[e["dentro_de"]] for e in estruturas if e.get("dentro_de") in valor}
    ancestrais = {}
    for v in valor.values():
        cadeia, w = [], v
        while w in pai:
            w = pai[w]
            if w == v or w in cadeia:
                raise ValueError("As estruturas do projeto estão umas dentro das outras em círculo.")
            cadeia.append(w)
        ancestrais[v] = set(cadeia)
    pares = {frozenset((v, w)) for v, a in ancestrais.items() for w in a}
    pares |= {frozenset((valor[e["id"]], valor[o])) for e in estruturas for o in e.get("sobrepoe", []) if o in valor and o != e["id"]}
    return ancestrais, pares


def pasta_derivada(dados, aid, cid):
    """O que a Forja calculou sobre uma TC de acervo: mapa de órgãos, guias e miniatura. Fica fora da pasta do acervo, que é de terceiro."""
    return dentro(dados, Path("derivados") / validar_id(aid) / validar_id(cid))


def mascara_do_acervo(dados, ac, cid, nome):
    """(arquivo, valores) da estrutura de referência que o próprio acervo traz para o caso, ou None."""
    if ac.get("formato") == "nnunet":
        item = item_do_indice(dados, ac["id"], cid) or {}
        valor = ((indice(dados).get("acervos") or {}).get(ac["id"]) or {}).get("rotulos", {}).get(nome)
        if item.get("arquivo_rotulos") and valor is not None:
            return Path(ac["raiz"]) / item["arquivo_rotulos"], [int(valor)]
        return None
    pastas = [Path(ac["raiz"]) / ac["estruturas"].format(id=cid)] if ac.get("estruturas") else []
    pastas.append(pasta_do_caso_no_acervo(ac, cid) / "segmentations")
    for p in pastas:
        if (p / f"{nome}.nii.gz").is_file():
            return p / f"{nome}.nii.gz", None
    return None




def referencia_caso(dados, ac, caso, referencia):
    cid = caso.get("original", caso["id"])
    if not referencia:
        return None, None
    if isinstance(referencia, dict):

        mapa = pasta_derivada(dados, ac["id"], cid) / "orgaos.nii.gz"
        valores = [int(v) for v, o in (ler_json(dados / "derivados/orgaos.json", {}) or {}).items() if o["chave"] in referencia["orgaos"]]
        return (mapa, valores) if mapa.is_file() and valores else (None, None)
    if ac.get("formato") == "nnunet":
        nome = Path(referencia).name.removesuffix(".nii.gz")
        return mascara_do_acervo(dados, ac, cid, nome) or (None, None)
    return dentro(pasta_do_caso_no_acervo(ac, cid), referencia), None


def estruturas_do_projeto(proj):
    """As estruturas que o modelo novo vai contornar. Projeto antigo tem uma só, a camada editável."""
    if proj.get("estruturas"):
        return [dict(e, legado=False) for e in proj["estruturas"]]
    ce = proj.get("camada_editavel", dict(nome="Estrutura", cor="#ff3b3b"))
    partida = dict(tipo="modelo", **{k: v for k, v in proj["partida_padrao"].items() if k in ("modelo",)},
                   rotulos=list((proj["partida_padrao"].get("rotulos") or {}).keys())) if proj.get("partida_padrao") else dict(tipo="vazio")
    return [dict(id="principal", nome=ce.get("nome", "Estrutura"), cor=ce.get("cor", "#ff3b3b"), valor=1, partida=partida, legado=True)]


def estruturas_editaveis(proj):
    """As que a pessoa desenha ou revisa na Forja. Estrutura vinda de modelo sem revisão entra direto no treino."""
    return [e for e in estruturas_do_projeto(proj) if e.get("origem", "desenho") == "desenho" or e.get("revisar")]


def fonte_de_modelo(est):
    """(tarefa, estrutura) da segmentação automática que alimenta a estrutura, ou None."""
    if est.get("origem") == "modelo" and est.get("modelo"):
        return est["modelo"]
    partida = est.get("partida") or {}
    if partida.get("tipo") == "segmentacao" and partida.get("tarefa"):
        return partida
    return None


def arquivo_segmentacao(tarefa, estrutura):
    return f"segmentacao/{nome_de_arquivo(tarefa)}/{nome_de_arquivo(estrutura)}.nii.gz"


def arquivos_da_estrutura(proj, est):
    if est.get("legado"):
        return dict(revisao=arquivo_revisao(proj), rascunho="rascunho/mascara.nii.gz", reserva="rascunho/nova.nii.gz", ficha_rascunho="rascunho/ficha.json",
                    ficha="revisao/ficha.json", codigo_rascunho="rascunho/codigo.json", codigo="revisao/codigo.json")
    base = nome_de_arquivo(est["nome"])
    return dict(revisao=f"revisao/{base}_revisada.nii.gz", rascunho=f"rascunho/{est['id']}/mascara.nii.gz", reserva=f"rascunho/{est['id']}/nova.nii.gz",
                ficha_rascunho=f"rascunho/{est['id']}/ficha.json", ficha=f"revisao/ficha_{est['id']}.json",
                codigo_rascunho=f"rascunho/{est['id']}/codigo.json", codigo=f"revisao/codigo_{est['id']}.json")


def marca_da_gravacao(pasta, arqs):
    """Muda quando alguém grava a estrutura: por ela a tela sabe se o desenho que abriu ainda é o último."""
    def de(rel):
        try:
            st = os.stat(pasta / rel)
            return f"{st.st_size}.{st.st_mtime_ns}"
        except OSError:
            return ""
    return de(arqs["ficha_rascunho"]) + "/" + de(arqs["ficha"])


def gravado(pasta, est, arqs):
    """O que está no disco de uma estrutura.

    vivo: há rascunho que nenhuma revisão encerrou. rascunho e revisao: o arquivo da máscara que confere com a ficha, ou None.
    """
    # GUARDA: a gravação vale a partir da ficha, escrita quando a máscara nova já está inteira no disco: a do rascunho na reserva, a
    # da revisão no histórico. Se o computador para antes da troca, o arquivo principal ainda é o que a ficha diz que ia sair, e a
    # máscara certa é a da reserva. Principal com qualquer outro conteúdo foi alterado por fora, e a estrutura não abre.
    ler = lambda rel: ler_json(dentro(pasta, rel), {}) if (pasta / rel).is_file() else {}
    ficha, em_curso = ler(arqs["ficha"]), ler(arqs["ficha_rascunho"])

    def conferida(f, principal, reserva):
        tem = sha_se_houver(dentro(pasta, principal))
        if tem and f.get("sha256") in (None, "", tem):
            return pasta / principal
        if reserva and f.get("sha256") and tem in (None, f.get("substitui")) and sha_se_houver(dentro(pasta, reserva)) == f["sha256"]:
            return pasta / reserva
        return None

    marca = em_curso.get("id") or em_curso.get("sha256") or sha_se_houver(pasta / arqs["rascunho"])
    vivo = bool(em_curso or marca) and (marca is None or marca != ficha.get("rascunho_encerrado"))
    no_historico = f"historico/{est['id']}/{ficha['versao_revisao']}/{ficha['arquivo']}" if ficha.get("versao_revisao") and ficha.get("arquivo") else None
    return dict(vivo=vivo, marca=marca, em_curso=em_curso if vivo else {}, ficha=ficha,
                rascunho=conferida(em_curso, arqs["rascunho"], arqs["reserva"]) if vivo else None,
                revisao=conferida(ficha, arqs["revisao"], no_historico))


def gravacao_do_desenho(g):
    """O nome da última gravação do médico, tirado do que gravado() devolve. Muda a cada vez que ele salva; vazio quando ele ainda não desenhou."""
    return str((g["marca"] if g["vivo"] else g["ficha"].get("versao_revisao") or g["ficha"].get("sha256")) or "")


def sugestao_guardada(pasta, est):
    """(ficha, arquivo) do que o código dá hoje para uma estrutura que o médico já desenhou, ou (None, None). É montar.py quem grava."""
    # GUARDA: sugestão estragada conta como nenhuma. Ela nunca impede de abrir nem de salvar o desenho.
    try:
        ficha = ler_json(pasta / f"sugestao/ficha_{est['id']}.json", {})
        if ficha.get("arquivo") and ficha.get("acordo"):
            arq = dentro(pasta, Path("sugestao") / ficha["arquivo"])
            if sha_se_houver(arq) == ficha.get("sha256"):
                return ficha, arq
    except (ValueError, OSError):
        pass
    return None, None


def sugestao_nova(pasta, est, arqs):
    """(ficha, arquivo) da sugestão que ainda difere do desenho, ou (None, None). Ela fica à vista enquanto ele desenha, mesmo salvando,
    até ele dispensar ou concluir a revisão."""
    ficha, arq = sugestao_guardada(pasta, est)
    if not ficha or not (ficha["acordo"]["acrescenta_ml"] or ficha["acordo"]["tira_ml"]) or ficha.get("dispensada") == ficha["sha256"]:
        return None, None
    g = gravado(pasta, est, arqs)
    if ficha.get("diante_de") != gravacao_do_desenho(g) and not g["vivo"]:
        return None, None
    return ficha, arq


def acordo(sugerida, desenho, voxel_ml):
    """Dice entre os dois e, em mL, o que a sugestão acrescenta ao desenho e o que ela tira."""
    a, b, dois = int(np.count_nonzero(sugerida)), int(np.count_nonzero(desenho)), int(np.count_nonzero(sugerida & desenho))
    return dict(dice=round(2 * dois / (a + b), 4) if a + b else 1.0, acrescenta_ml=round((a - dois) * voxel_ml, 2), tira_ml=round((b - dois) * voxel_ml, 2))




class Aberto(dict):
    """O caso aberto. As camadas (bit 0: a estrutura em edição; os outros: as guias) só são montadas quando alguém pede."""

    def __missing__(self, chave):
        if chave != "camadas":
            raise KeyError(chave)
        bits = self["bits"]
        if self["carregada"] is not None:
            bits = bits | self["carregada"][self["corte"]].astype("<u2")
        self[chave] = para_tela(bits)
        return self[chave]


class Forge:
    PACOTE_PASSO_S = 30
    PACOTE_PARADO_S = 2 * 3600

    def __init__(self, cfg):
        self.cfg = cfg
        self.dados = pasta_local(cfg["dados"])
        self.lock = threading.Lock()
        self.nuvem = anatomia.Nuvem(self.dados, cfg["nuvem"]) if cfg.get("nuvem") else None
        self.abertos = {}
        self.estados = {}
        self.lote_proc = None
        self.baixar_proc = None
        self.importar_proc = None
        self.exportar_proc = None
        self.transporte = dict(rodando=False)


    # GUARDA: lote, exportação, importação, download e pacote offline seguem até o fim quando o servidor fecha, para não perder horas
    # de trabalho. Por isso a saída deles vai para um arquivo, nunca para um cano do servidor, e cada um segura uma trava enquanto
    # roda: é por ela que o servidor aberto depois sabe que ainda há trabalho em curso.
    def rodando(self, atributo, pasta, nome):
        proc = getattr(self, atributo)
        return (proc is not None and proc.poll() is None) or travada(pasta, nome)

    def lancar(self, atributo, pasta, nome, args, log, ocupado):
        """Confere e abre sob a mesma trava: dois pedidos juntos não abrem dois processos."""
        with self.lock:
            if self.rodando(atributo, pasta, nome):
                raise ValueError(ocupado)
            if atributo in ("baixar_proc", "importar_proc") and self.transporte_estado()["rodando"]:
                raise ValueError("Aguarde o pacote offline.")
            with open(log, "a", encoding="utf-8") as saida:
                proc = subprocess.Popen(args, stdout=saida, stderr=subprocess.STDOUT, cwd=str(APP),
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            setattr(self, atributo, proc)
        return proc


    def acervos(self):
        return ler_json(self.dados / "acervo" / "acervos.json", {"acervos": []})["acervos"]

    def acervo(self, aid):
        for a in self.acervos():
            if a["id"] == aid:
                return a
        raise ValueError(f"Acervo desconhecido: {aid}")

    def registro(self):
        return ler_json(self.dados / "forge_projetos.json", {"projetos": []})

    def projeto(self, pid):
        for p in self.registro()["projetos"]:
            if p["id"] == pid:
                if p.get("arquivado"):
                    raise Recusa("Este projeto está arquivado. Os dados dele continuam na estação.", 404)
                if p.get("editavel"):
                    pasta = dentro(self.dados, p["pasta"])
                    info = ler_json(pasta / "projeto.json")
                    if info is None:
                        raise ValueError(f"projeto.json ausente em {p['pasta']}")
                    conferir_casos(info.get("casos", []))
                    return dict(info, id=pid, editavel=True, _pasta=pasta)
                return dict(p, _pasta=None)
        raise ValueError(f"Projeto desconhecido: {pid}")

    def migrar_casos(self, pid):
        """Migração local explícita, com a fila parada. Preserva as pastas e as fichas originais."""
        import shutil
        import tempfile
        from contextlib import ExitStack

        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        pasta = proj["_pasta"]
        with ExitStack() as pilha:
            for raiz, nome in ((pasta, "lote"), (pasta, "exportacao"), (self.dados, "revisao"), (self.dados, "projetos")):
                pilha.enter_context(trava(raiz, nome, espera=0))
            arq = pasta / "projeto.json"
            info = ler_json(arq)
            conferir_casos(info["casos"])
            novos, transferir = [], []
            for c in info["casos"]:
                if "original" in c:
                    novos.append(c)
                    continue
                novo = dict(c, **self.novo_caso(c))
                novos.append(novo)
                origem = dentro(pasta, Path("casos") / c["id"])
                alvo = dentro(pasta, Path("casos") / novo["id"])
                transferir.append((origem, alvo))
            conferir_casos(novos)
            if not transferir:
                return 0

            def inventario(base):
                if not base.exists():
                    return {}
                arquivos = {}
                for local in base.rglob("*"):
                    rel = local.relative_to(base)
                    if local.is_symlink() or dentro(base, rel) != local:
                        raise Conflito("Vínculo de pasta na migração. Confira a origem.")
                    if local.is_file():
                        arquivos[rel] = sha(local)
                return arquivos

            for origem, alvo in transferir:
                esperado = inventario(origem)
                if alvo.exists() and inventario(alvo) != esperado:
                    raise Conflito("Destino de migração ocupado. Confira o caso " + origem.name)
                if esperado and not alvo.exists():
                    with tempfile.TemporaryDirectory(dir=alvo.parent) as td:
                        copia = Path(td) / "caso"
                        shutil.copytree(origem, copia)
                        if inventario(copia) != esperado or inventario(origem) != esperado:
                            raise Conflito("O caso mudou durante a migração.")
                        copia.rename(alvo)
            backup = dentro(pasta, "projeto_antes_" + sha(arq) + ".json")
            if not backup.exists():
                gravar_atomico(backup, lambda p: shutil.copyfile(arq, p))
            if sha(arq) != sha(backup):
                raise Conflito("O projeto mudou durante a migração.")
            gravar_json(arq, dict(info, casos=novos))
            return len(transferir)

    def partida_da_estrutura(self, proj, pasta, caso, est):
        """Rascunho de partida da estrutura no caso: o do lote (projeto antigo), o que o médico fez em outro projeto, o marcado no caso,
        o automático guardado na TC ou a segmentação automática. A receita repetida neste projeto vale mais que o que veio de outro."""
        if est.get("legado"):
            return caso.get("partida") if caso.get("partida") and (pasta / caso["partida"]).is_file() else None
        rel = (caso.get("partidas") or {}).get(est["id"])
        rel = rel if rel and (pasta / rel).is_file() else None
        guardada, do_medico = anatomia.partida(pasta, est)
        if guardada and (not rel or do_medico and not rel.endswith("_receita.nii.gz")):
            return guardada
        if rel:
            return rel
        fonte = fonte_de_modelo(est)
        if fonte:
            rel = arquivo_segmentacao(fonte["tarefa"], fonte["estrutura"])
            if self.segmentacao_valida(proj, caso, fonte["tarefa"], [fonte["estrutura"]]) and (pasta / rel).is_file():
                return rel
        return None

    def segmentacao_valida(self, proj, caso, tarefa, nomes=(), imagem_sha=None):
        base = dentro(proj["_pasta"], Path("casos") / caso["id"] / "segmentacao" / nome_de_arquivo(tarefa))
        ficha = ler_json(dentro(base, "ficha.json"), {})
        if not ficha:
            return None
        ref = dict(tarefa=tarefa)
        self.conferir_licenca_derivado(ref, proj, tarefa)
        if (not ficha.get("sha256_pesos") or ficha.get("licenca_modelo") != ref["licenca"]
                or ficha.get("status") != "rascunho" or not ficha.get("concluida") or ficha.get("tarefa") != tarefa
                or ficha.get("caso") != caso["id"] or ficha.get("acervo") != caso["acervo"] or ficha.get("projeto") != proj["id"]):
            return None
        _, _, imagem = self.imagem_caso(proj, caso)
        if ficha.get("sha256_tc") != (imagem_sha or sha_do_arquivo(imagem)):
            return None
        itens = ficha.get("estruturas") or {}
        ausentes = set(ficha.get("ausentes") or [])
        pedidos = nomes or list((ficha.get("rotulos") or {}).values())
        if not pedidos or not ficha.get("rotulos"):
            return None
        pedido = next((s for s in proj.get("segmentacoes", []) if s["tarefa"] == tarefa), {})
        for nome in pedidos:
            nome = ficha.get("rotulos", {}).get(str(nome), nome)
            if nome not in ficha["rotulos"].values():
                return None
            esperado = pedido.get("pos_por_estrutura", {}).get(nome, pedido.get("pos_processamento", False))
            if esperado != ficha.get("pos_por_estrutura", {}).get(nome, ficha.get("pos_processamento", False)):
                return None
            chave = nome_de_arquivo(nome)
            arq = dentro(base, chave + ".nii.gz")
            if nome in ausentes and chave not in itens and not arq.exists():
                continue
            info = itens.get(chave, {})
            if info.get("nome") != nome or not arq.is_file() or sha(arq) != info.get("sha256"):
                return None
        return ficha

    def elegibilidade(self, proj, pasta, caso, est, imagem_sha=None, origem=None):
        arqs = arquivos_da_estrutura(proj, est)
        g = gravado(pasta, est, arqs)
        if g["vivo"]:
            return None, "em_edicao", {}
        editavel = est.get("origem", "desenho") == "desenho" or est.get("revisar")
        fonte = fonte_de_modelo(est)
        if fonte:
            self.conferir_licenca_derivado(dict(fonte), proj, est["nome"])
        ac, raiz, imagem = origem() if origem else self.imagem_caso(proj, caso)
        if editavel:
            ficha, arq = g["ficha"], g["revisao"] or pasta / arqs["revisao"]
            if not ficha and not arq.exists():
                return None, "rascunho_ia" if self.partida_da_estrutura(proj, pasta, caso, est) else "vazio", {}
            est_ref = dict(id=est["id"], nome=est["nome"], valor=est.get("valor", 1))
            if (not arq.is_file() or ficha.get("estrutura") != est_ref or ficha.get("caso") != caso["id"]
                    or ficha.get("projeto") != proj["id"] or ficha.get("acervo") != ac["id"]
                    or not ficha.get("revisor") or ficha.get("sha256_tc") != (imagem_sha or sha_do_arquivo(imagem))
                    or ficha.get("sha256") != sha_do_arquivo(self.conferir_origem(proj, arq, raiz))):
                return None, "invalido", {}
            status = ficha.get("status")
            if ficha.get("voxels") == 0 and not ficha.get("vazio_confirmado"):
                # GUARDA: máscara vazia ensina à rede que a estrutura não existe ali; só vale quando o médico confirmou.
                return None, "vazia" if status == "revisado" else status, ficha
            return (arq if status in ("revisado", "duvida") else None), status, ficha
        ficha = self.segmentacao_valida(proj, caso, fonte["tarefa"], [fonte["estrutura"]], imagem_sha)
        if not ficha:
            return None, "pendente", {}
        if fonte["estrutura"] in ficha.get("ausentes", []):
            return None, "ausente", ficha
        arq = dentro(pasta, arquivo_segmentacao(fonte["tarefa"], fonte["estrutura"]))
        return self.conferir_origem(proj, arq, raiz), "automatico", ficha

    def estado_estrutura(self, proj, pasta, caso, est, origem=None):
        try:
            arq, estado, ficha = self.elegibilidade(proj, pasta, caso, est, origem=origem)
            nova, _ = sugestao_nova(pasta, est, arquivos_da_estrutura(proj, est))
            return dict(estado=estado, revisor=ficha.get("revisor"), fim=ficha.get("fim"),
                        exportavel=bool(arq and estado in ("revisado", "automatico")), exportavel_com_duvida=bool(arq),
                        **(dict(sugestao=dict(nova["acordo"], ml=nova["ml"], em=nova["em"], sha256=nova["sha256"])) if nova else {}))
        except (OSError, ValueError, KeyError) as erro:
            return dict(estado="invalido", motivo=str(erro), exportavel=False)

    def conferir_exportacao(self, proj, caso):
        protocolo.validar_licenca(proj.get("licenca_alvo"), exportar=True)
        ac, _, imagem = self.imagem_caso(proj, caso)
        item = item_do_indice(self.dados, ac["id"], caso.get("original", caso["id"])) or {}
        if (not licenca_publica(ac.get("licenca")) or ac.get("classe_licenca") == "propria"
                or ac["id"].startswith("proprio_") or (item.get("licenca") and item["licenca"] != ac["licenca"])):
            raise ValueError("Uso local ou licença de imagem pendente. Transferência bloqueada.")
        if ("by-sa" in ac["licenca"].lower() or ac.get("classe_licenca") == "compartilha_igual") and "by-sa" not in proj["licenca_alvo"].lower():
            raise ValueError("Licença de destino incompatível com a imagem.")
        divisao = str(item.get("divisao") or "").lower()
        if (divisao not in ("", "treino", "train", "training", "tr")
                or (ac["id"] == "atlas_cardiaco_aberto" and not divisao)):
            raise ValueError("Caso de avaliação reservado.")
        if item.get("grupo") and item["grupo"] in indice(self.dados).get("reservados", set()):
            raise ValueError("Outra cópia deste grupo está reservada para avaliação.")
        return ac, imagem, item

    def estado_caso(self, proj, caso):
        pasta = dentro(proj["_pasta"], Path("casos") / caso["id"])
        origem = functools.lru_cache(maxsize=1)(lambda: self.imagem_caso(proj, caso))
        por = {e["id"]: self.estado_estrutura(proj, pasta, caso, e, origem) for e in estruturas_do_projeto(proj)}
        estados = [v["estado"] for v in por.values()]
        pronto = bool(por) and all(v["exportavel"] for v in por.values())
        if pronto:
            estado = "automatico" if "automatico" in estados else "revisado"
        else:
            estado = next((s for s in ("invalido", "descartado", "duvida", "vazia", "em_edicao", "pendente", "ausente",
                                       "rascunho_ia", "vazio") if s in estados), "vazio")
        fichas = sorted((v for v in por.values() if v.get("fim")), key=lambda v: v["fim"])
        segmentado = []
        for seg in proj.get("segmentacoes", []):
            try:
                if self.segmentacao_valida(proj, caso, seg["tarefa"], seg.get("estruturas")):
                    segmentado.append(seg["tarefa"])
            except (OSError, ValueError):
                continue
        bloqueio = ""
        com_duvida = bool(por) and all(v.get("exportavel_com_duvida") for v in por.values())
        if com_duvida:
            try:
                self.conferir_exportacao(proj, caso)
            except (OSError, ValueError) as erro:
                bloqueio = str(erro)
        return dict(estado=estado, exportavel=pronto and not bloqueio, exportavel_com_duvida=com_duvida and not bloqueio,
                    bloqueio=bloqueio, revisor=fichas[-1]["revisor"] if fichas else None,
                    fim=fichas[-1]["fim"] if fichas else None, estruturas=por, segmentado=segmentado)

    def estados_dos_casos(self, proj, casos):
        """O estado de cada caso, na ordem pedida. Quase todo o tempo é espera do disco, por isso vários de uma vez, e o caso em que
        nenhum arquivo mudou desde a última conta não é conferido de novo."""
        fichas = [carimbo(p) for p in (Path(proj["_pasta"]) / "projeto.json", self.dados / "acervo/acervos.json", self.dados / "acervo/indice.json")]

        def um(caso):
            chave, pasta = (proj["id"], caso["id"]), dentro(proj["_pasta"], Path("casos") / caso["id"])
            marca, tc, estado = self.estados.get(chave, (None, None, None))
            # GUARDA: o carimbo é tirado antes da conta. Quem gravar no meio dela muda o carimbo, e a próxima lista refaz o caso.
            agora = fichas, arvore(pasta), tc and carimbo(tc)
            if marca != agora:
                try:
                    tc = self.imagem_caso(proj, caso)[2]
                except (OSError, ValueError):
                    tc = None
                agora = fichas, agora[1], tc and carimbo(tc)
                estado = self.estado_caso(proj, caso)

                self.estados[chave] = (agora if tc else None), tc, estado
            return estado
        with ThreadPoolExecutor(8) as fila:
            return list(fila.map(um, casos))

    def resumo_projetos(self):
        saida = []
        for p in self.registro()["projetos"]:
            if p.get("arquivado"):
                continue
            try:
                if p.get("editavel"):
                    proj = self.projeto(p["id"])
                    casos = proj.get("casos", [])
                    todos = self.estados_dos_casos(proj, casos)
                    estados = [t["estado"] for t in todos]
                    editaveis = estruturas_editaveis(proj)
                    por_estrutura = [dict(id=e["id"], nome=e["nome"], cor=e["cor"],
                                         revisados=sum((t.get("estruturas") or {}).get(e["id"], {}).get("estado") == "revisado" for t in todos)) for e in editaveis]
                    saida.append(dict(id=p["id"], nome=proj["nome"], versao=proj.get("versao"), editavel=True, por_estrutura=por_estrutura,
                                      amostra=list(itertools.islice((c["id"] for c in casos if self.arquivo_miniatura(proj, c)), 4)), ordem=proj.get("ordem", 100),
                                      estrutura=proj.get("estrutura"), licenca_alvo=proj.get("licenca_alvo"),
                                      sala_limpa=proj.get("sala_limpa", False), meta=proj.get("meta_casos"),
                                      casos=len(estados), revisados=estados.count("revisado"),
                                      vazias_a_confirmar=[dict(caso=c["id"], original=c.get("original", c["id"]), estrutura=e["nome"])
                                                          for c, t in zip(casos, todos) for e in editaveis if t["estruturas"][e["id"]]["estado"] == "vazia"],
                                      rascunhos=sum(e in ("rascunho_ia", "em_edicao") for e in estados),
                                      descricao=proj.get("descricao", "")))
                else:
                    saida.append({k: v for k, v in p.items() if not k.startswith("_")})
            except (ValueError, OSError, KeyError) as e:
                saida.append(dict(id=p["id"], nome=p.get("nome", p["id"]), erro=str(e)))
        return saida

    def novo_caso(self, c):
        aid, original = c["acervo"], validar_id(c["id"])
        self.acervo(aid)
        if not atlas_ok(aid, original):
            raise PermissionError("Caso fora da seleção permitida do atlas.")
        return dict(id=chave_caso(aid, original), acervo=aid, original=original)

    def imagem_caso(self, proj, caso):
        ac = self.acervo(caso["acervo"])
        cid = caso.get("original", caso["id"])
        if not atlas_ok(ac["id"], cid) or (proj.get("acervos_permitidos") and ac["id"] not in proj["acervos_permitidos"]):
            raise PermissionError("Acervo ou caso fora da seleção permitida.")
        pasta_local(ac["raiz"])
        pasta = pasta_do_caso_no_acervo(ac, cid)
        imagem = self.conferir_origem(proj, caminho_imagem(self.dados, ac, cid), pasta)
        return ac, pasta, imagem

    def criar_projeto(self, corpo):
        with trava(self.dados, "projetos"):
            return self._criar_projeto(corpo)

    def _criar_projeto(self, corpo):
        if not str(corpo.get("meta_casos", 30)).isdigit() or int(corpo.get("meta_casos", 30)) < 1:
            raise ValueError("Informe uma meta de pelo menos um caso.")
        nome = corpo.get("nome", "").strip()
        if not nome:
            raise ValueError("Informe o nome do projeto.")
        reg = self.registro()
        base = slug(nome)
        pid, n = base, 2
        while any(p["id"] == pid for p in reg["projetos"]):
            pid, n = f"{base}_{n}", n + 1
        pasta = Path("projetos") / pid
        permitidos = corpo.get("acervos_permitidos", [])
        casos = [self.novo_caso(c) for c in corpo.get("casos", []) if not permitidos or c["acervo"] in permitidos]
        conferir_casos(casos)
        info = dict(id=pid, nome=nome, versao="0.1", estrutura=corpo.get("estrutura", "").strip() or nome,
                    descricao=corpo.get("descricao", "").strip(), licenca_alvo=protocolo.validar_licenca(corpo.get("licenca_alvo", "Apache-2.0")),
                    sala_limpa=bool(corpo.get("sala_limpa", True)), acervos_permitidos=permitidos,
                    camada_editavel=dict(nome=corpo.get("rotulo", "Estrutura"), cor=corpo.get("cor", "#ff3b3b")),
                    guias=[], fontes_proibidas=ler_json(self.dados / "forge_projetos.json", {}).get("fontes_proibidas_padrao", []),
                    meta_casos=int(corpo.get("meta_casos", 30)), casos=casos,
                    criado_em=datetime.now().isoformat(timespec="seconds"))
        if corpo.get("filtro_acervo"):
            info["filtro_acervo"] = dict(corpo["filtro_acervo"], casos_que_passaram=corpo.get("total_filtrado"),
                                         amostra=corpo.get("amostra"))
        if corpo.get("regiao_trabalho"):
            referencia = str(corpo["regiao_trabalho"])
            if Path(referencia).drive or Path(referencia).root or ".." in Path(referencia).parts:
                raise ValueError("Use uma referência relativa ao acervo.")
            info["regiao_trabalho"] = referencia
        if "estruturas" in corpo and not 1 <= len(corpo["estruturas"]) <= 255:
            raise ValueError("Escolha de 1 a 255 estruturas.")
        if corpo.get("estruturas"):
            info["estruturas"] = self.estruturas_pedidas(corpo["estruturas"], info)
            primeira = next((e for e in info["estruturas"] if e["origem"] == "desenho" or e.get("revisar")), info["estruturas"][0])
            info["camada_editavel"] = dict(nome=primeira["nome"], cor=primeira["cor"])
        info["segmentacoes"] = self.segmentacoes_pedidas(corpo.get("segmentacoes") or [], info)
        self.conferir_coorte(info)
        etapas = self.etapas_pedidas(corpo, info)
        if etapas:
            info["lote"] = dict(etapas=etapas, margem_mm=30.0)
        gravar_json(self.dados / pasta / "projeto.json", info)
        reg["projetos"].append(dict(id=pid, pasta=str(pasta).replace("\\", "/"), editavel=True))
        gravar_json(self.dados / "forge_projetos.json", reg)
        self.trazer_guardadas(pid, [c["id"] for c in casos])
        return dict(id=pid)

    def trazer_guardadas(self, pid, quais):
        """O que as TCs já têm das estruturas deste projeto, feito em outro projeto ou no mapa de órgãos, vira a partida delas aqui.
        Devolve o que falhou: sem a partida guardada, a TC abre do mesmo jeito."""
        proj, falhas = self.projeto(pid), []
        for caso in proj.get("casos", []):
            if caso["id"] in quais:
                try:
                    anatomia.trazer(self.dados, proj, caso, dentro(proj["_pasta"], Path("casos") / caso["id"]), [e for e in estruturas_editaveis(proj) if not e.get("legado")])
                except (OSError, ValueError, Conflito) as erro:
                    falhas.append(str(erro))
        return falhas

    def estruturas_pedidas(self, lista, info):
        """Estruturas do modelo novo: nome, cor, valor no rótulo e de onde vêm (desenho ou outro modelo, renomeada)."""
        saida, nomes = [], set()
        for n, e in enumerate(lista, 1):
            nome = str(e.get("nome") or "").strip()
            if not nome:
                raise ValueError(f"A estrutura {n} está sem nome.")
            if nome.casefold() == "background":
                raise ValueError("O nome background é reservado.")
            if nome_de_arquivo(nome).lower() in nomes:
                raise ValueError(f"Duas estruturas com o nome {nome}.")
            nomes.add(nome_de_arquivo(nome).lower())
            item = dict(id=nome_de_arquivo(nome).lower(), nome=nome, cor=str(e.get("cor") or CORES[(n - 1) % len(CORES)]), valor=n,
                        origem="modelo" if e.get("origem") == "modelo" else "desenho")
            fonte = e.get("modelo") if item["origem"] == "modelo" else (e.get("partida") if (e.get("partida") or {}).get("tipo") == "segmentacao" else None)
            if fonte:
                if not fonte.get("tarefa") or not fonte.get("estrutura"):
                    raise ValueError(f"{nome}: escolha a tarefa e a estrutura de origem.")
                ref = dict(tarefa=str(fonte["tarefa"]), estrutura=str(fonte["estrutura"]), nome_original=str(fonte.get("nome_original") or fonte["estrutura"]),
                           motor=str(fonte.get("motor") or "nnunet"), licenca=str(fonte.get("licenca") or ""), modelo=str(fonte.get("modelo") or fonte["tarefa"]))
                ref["pos_processamento"] = fonte.get("pos_processamento") is True
                self.conferir_licenca_derivado(ref, info, nome)
                if item["origem"] == "modelo":
                    item["modelo"] = ref
                    item["revisar"] = bool(e.get("revisar"))
                else:
                    item["partida"] = dict(tipo="segmentacao", **ref)
            elif item["origem"] == "modelo":
                raise ValueError(f"{nome}: escolha o modelo de onde a estrutura vem.")
            saida.append(item)
        return saida

    def conferir_licenca_derivado(self, ref, info, nome):
        """Rótulo de outro modelo que entra no treino faz do modelo novo um derivado dos pesos dele."""
        alvo = protocolo.validar_licenca(info["licenca_alvo"])
        m = protocolo.validar_fonte(achar_local_suite(), ref)
        if not m or m.get("bancada") or m.get("classe") not in ("aberta", "compartilha_igual"):
            raise ValueError(f"{nome}: tarefa ausente ou licença dos pesos não autorizada no catálogo.")
        lic = m["licenca_pesos"]
        classe = m["classe"]
        ref["licenca"] = lic
        ref["licenca_conferida_em"] = "catálogo da The Forge"
        if classe == "compartilha_igual" and alvo not in (protocolo.ADIAR, "CC BY-SA 4.0"):
            raise ValueError(f"{nome}: os pesos de {ref['tarefa']} são {lic}; o modelo novo teria de sair CC BY-SA.")

    def segmentacoes_pedidas(self, lista, info):
        """Segmentações automáticas do projeto: o que a fila roda em cada caso, para servir de guia ou de origem."""
        saida = {}
        for s in lista:
            tarefa = str(s.get("tarefa") or "").strip()
            if not tarefa:
                continue
            self.conferir_licenca_derivado(s, info, tarefa)
            item = saida.setdefault(tarefa, dict(tarefa=tarefa, nome=str(s.get("nome") or tarefa), motor=str(s.get("motor") or "nnunet"),
                                                 estruturas=[], pos_processamento=bool(s.get("pos_processamento")),
                                                 licenca=str(s.get("licenca") or "")))
            for e in s.get("estruturas") or []:
                if e not in item["estruturas"]:
                    item["estruturas"].append(str(e))
        completas = {t for t, item in saida.items() if not item["estruturas"]}
        for e in info.get("estruturas", []):
            fonte = fonte_de_modelo(e)
            if fonte:
                item = saida.setdefault(fonte["tarefa"], dict(tarefa=fonte["tarefa"], nome=fonte.get("modelo") or fonte["tarefa"], motor=fonte["motor"],
                                                             estruturas=[], pos_processamento=False, licenca=fonte.get("licenca", "")))
                modos = item.setdefault("pos_por_estrutura", {})
                chave = fonte["estrutura"]
                pos = fonte.get("pos_processamento", item["pos_processamento"])
                if chave in modos and modos[chave] != pos:
                    raise ValueError("Uma mesma estrutura não pode ter dois processamentos na mesma tarefa.")
                modos[chave] = pos
                item["pos_processamento"] = any(modos.values())
                if fonte["tarefa"] not in completas and fonte["estrutura"] not in item["estruturas"]:
                    item["estruturas"].append(fonte["estrutura"])
        return list(saida.values())

    def conferir_coorte(self, info):
        modalidades = set()
        for s in info.get("segmentacoes", []):
            if s["tarefa"].startswith("suite_"):
                grupo = protocolo.tabela(achar_local_suite()).get(s["tarefa"])
                if not grupo:
                    raise ValueError("O protocolo contém uma tarefa desconhecida.")
                modalidades.add(grupo["modalidade"])
            elif s.get("motor") == "nnunet":
                modalidades.add("TC")
        if len(modalidades) > 1:
            raise ValueError("Crie protocolos separados para TC e RM.")
        acervos = {a["id"]: a for a in self.acervos()}
        for caso in info.get("casos", []):
            ac = acervos[caso["acervo"]]
            if modalidades:
                protocolo.verificar_modalidade(self.dados, caso, next(iter(modalidades)))
            if info["licenca_alvo"] not in (protocolo.ADIAR, "CC BY-SA 4.0") and (
                    ac.get("classe_licenca") == "compartilha_igual" or "by-sa" in str(ac.get("licenca")).lower()):
                raise ValueError("A licença da imagem exige CC BY-SA 4.0.")

    def configurar(self, pid, corpo):
        with trava(self.dados, "projetos"):
            return self._configurar(pid, corpo)

    def _configurar(self, pid, corpo):
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        info = ler_json(proj["_pasta"] / "projeto.json")
        if "licenca_alvo" in corpo:
            if self.rodando("exportar_proc", proj["_pasta"], "exportacao"):
                raise ValueError("Aguarde a exportação antes de alterar a licença.")
            info["licenca_alvo"] = protocolo.validar_licenca(corpo["licenca_alvo"])
            for est in info.get("estruturas", []):
                fonte = fonte_de_modelo(est)
                if fonte:
                    self.conferir_licenca_derivado(fonte, info, est["nome"])
            for ref in info.get("segmentacoes", []):
                self.conferir_licenca_derivado(dict(ref), info, ref["tarefa"])
            for modelo in ((info.get("modelo_base") or {}).get("id"), (info.get("partida_padrao") or {}).get("modelo")):
                if modelo:
                    self.conferir_licenca_derivado(dict(tarefa=modelo), info, modelo)
        if "segmentacoes" in corpo:
            info["segmentacoes"] = self.segmentacoes_pedidas(corpo["segmentacoes"], info)
        conferir_casos(info["casos"])
        self.conferir_coorte(info)
        gravar_json(proj["_pasta"] / "projeto.json", info)
        return dict(ok=True, segmentacoes=info.get("segmentacoes", []))


    def segmentacao_itens(self, pid, corpo):
        """Os itens que a fila da Local Suite recebe (origem forge): TC de entrada e pasta de saída dentro do projeto."""
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        segs = proj.get("segmentacoes") or []
        if not segs:
            raise ValueError("O projeto não tem segmentação automática definida.")
        quero = set(corpo.get("casos") or [])
        refazer = bool(corpo.get("refazer"))
        itens = []
        for c in proj.get("casos", []):
            if quero and c["id"] not in quero:
                continue
            _, _, nifti = self.imagem_caso(proj, c)
            for s in segs:
                self.conferir_licenca_derivado(dict(s), proj, s["tarefa"])
                saida = proj["_pasta"] / "casos" / c["id"] / "segmentacao" / nome_de_arquivo(s["tarefa"])
                if not refazer and self.segmentacao_valida(proj, c, s["tarefa"], s.get("estruturas")):
                    continue
                itens.append(dict(origem="forge", uid=f"forge:{pid}:{c['id']}:{s['tarefa']}", nifti=str(nifti), saida=str(saida),
                                  motor=s.get("motor", "nnunet"), tarefas={s["tarefa"]: 1}, estruturas=s.get("estruturas") or [],
                                  pos_processamento=bool(s.get("pos_processamento")), pos_por_estrutura=s.get("pos_por_estrutura", {}),
                                  rotulo=f"The Forge · {proj['nome']} · {c['id']}"))
        return dict(itens=itens, projeto=pid)

    def segmentacao_enviada(self, pid, corpo):
        with trava(self.dados, "projetos"):
            return self._segmentacao_enviada(pid, corpo)

    def _segmentacao_enviada(self, pid, corpo):
        proj = self.projeto(pid)
        arq = proj["_pasta"] / "segmentacao_fila.json"
        reg = ler_json(arq, {"enviados": []})
        pedido = corpo.get("pedido")
        if pedido and pedido in reg.get("pedidos", []):
            return dict(ok=True, repetido=True)
        if pedido:
            reg["pedidos"] = (reg.get("pedidos", []) + [pedido])[-2000:]
        agora = datetime.now().isoformat(timespec="seconds")
        for uid in corpo.get("uids", []):
            reg["enviados"].append(dict(uid=uid, em=agora, via=corpo.get("via", "suite")))
        # GUARDA: a suíte pode devolver menos cartões que itens (pedido repetido); por isso os ids ficam numa lista à parte, sem casar por posição.
        reg["cartoes"] = (reg.get("cartoes", []) + [c for c in corpo.get("cartoes", []) if c])[-2000:]
        reg["enviados"] = reg["enviados"][-2000:]
        gravar_json(arq, reg)
        return dict(ok=True)

    def catalogo_segmentacao(self):
        return protocolo.catalogo(achar_local_suite())

    def segmentar_local(self, pid, corpo):
        proj = self.projeto(pid)
        ls = achar_local_suite()
        for s in proj.get("segmentacoes") or []:
            self.conferir_licenca_derivado(dict(s), proj, s["tarefa"])
            m = protocolo.validar_fonte(ls, s)
            if not m or not m.get("instalado"):
                raise ValueError(f"Instale os pesos de {s.get('nome') or s['tarefa']} na Local Suite.")
        return self.lote_iniciar(pid, casos=corpo.get("casos") or None, segmentar=True)

    def exportar(self, pid, corpo):
        """Monta o conjunto de treino do nnU-Net com LICENCAS.md, num processo à parte."""
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        protocolo.validar_licenca(proj.get("licenca_alvo"), exportar=True)
        numero = int(corpo.get("dataset") or 501)
        if not 100 <= numero <= 999:
            raise ValueError("O número do Dataset vai de 100 a 999.")
        prioridades = corpo.get("prioridades", {})
        if not isinstance(prioridades, dict) or len(prioridades) > 300 or any(
                not re.fullmatch("[0-9a-f]{64}", k) or type(v) is not int or not 1 <= v <= 255
                for k, v in prioridades.items()):
            raise ValueError("Prioridades de exportação inválidas. Confira as sobreposições.")
        args = [sys.executable, "-B", str(APP / "forge_exportar.py"), "--dados", str(self.dados), "--projeto", pid, "--dataset", str(numero)]
        args.extend(["--prioridades", json.dumps(prioridades, separators=(",", ":"))])
        if corpo.get("prv_da"):
            args.append("--prv-da")
        if corpo.get("incluir_duvida"):
            args.append("--incluir-duvida")
        self.lancar("exportar_proc", proj["_pasta"], "exportacao", args, proj["_pasta"] / "exportacao.log", "Já há uma exportação rodando.")
        return dict(ok=True)

    def exportacao_estado(self, pid):
        proj = self.projeto(pid)
        return dict(rodando=self.rodando("exportar_proc", proj["_pasta"], "exportacao"), progresso=ler_json(proj["_pasta"] / "exportacao.json"))

    def etapas_pedidas(self, corpo, info):
        """Guias por modelos abertos, rascunho por um rótulo de modelo aberto e pesos de partida para o ajuste fino.
        Recusa o que a licença dos pesos não deixa virar o modelo pretendido."""
        import forge_modelos
        cat = {m["id"]: m for m in forge_modelos.catalogo(achar_local_suite())}
        aberta = "não comercial" not in info["licenca_alvo"].lower()

        def conferir(mid, uso):
            m = cat.get(mid)
            if m is None or not m["instalado"]:
                raise ValueError(f"Modelo {mid} não está instalado na Local Suite.")
            if m.get("bancada") or not m["serve_aberto"]:
                raise ValueError(f"{m['nome']} não serve a {uso} de um modelo {info['licenca_alvo']}: {m['nota']}")
            # GUARDA: rascunho e pesos de partida fazem do modelo novo um derivado; CC BY-SA obriga o derivado a
            # sair CC BY-SA. Guia só orienta o desenho e não entra aqui.
            if uso != "guia" and m["classe"] == "compartilha_igual" and info["licenca_alvo"] not in (protocolo.ADIAR, "CC BY-SA 4.0"):
                raise ValueError(f"{m['nome']} tem pesos {m['licenca_pesos']}: o {uso} obriga o modelo novo a sair "
                                 f"CC BY-SA, e o projeto pede {info['licenca_alvo']}.")
            return m

        etapas, cores = [], ["#ff9f43", "#5b8cff", "#ff6b81", "#feca57", "#a29bfe", "#48dbfb", "#e056fd", "#1dd1a1"]
        for mid in corpo.get("guias_modelos", []):
            m = conferir(mid, "guia")
            arq = "guias/MOOSE_cardiaco.nii.gz" if mid == "moose-cardiac" else f"guias/{mid}.nii.gz"
            etapas.append(dict(tipo="modelo", modelo=mid, arquivo=arq))
            rot = {k: dict(nome=v, cor=cores[i % len(cores)]) for i, (k, v) in enumerate(sorted(m["rotulos"].items(), key=lambda kv: int(kv[0])))}
            info["guias"].append(dict(id=mid, nome=m["nome"], origem="caso", arquivo=arq,
                                      fonte=f"{m['nome']}, pesos {m['licenca_pesos']}", rotulos=rot))
        partida = corpo.get("partida") or {}
        if partida.get("tipo") == "modelo":
            m = conferir(partida["modelo"], "rascunho")
            rotulos = [str(r) for r in (partida.get("rotulos") or [partida.get("rotulo")]) if r is not None]
            if not rotulos or any(r not in m["rotulos"] for r in rotulos):
                raise ValueError("Escolha o rótulo do modelo que vira o rascunho.")
            etapas.append(dict(tipo="partida_modelo", modelo=m["id"], rotulos=rotulos))
            info["partida_padrao"] = dict(tipo="modelo", modelo=m["id"], rotulos={r: m["rotulos"][r] for r in rotulos},
                                          licenca_pesos=m["licenca_pesos"])
        base = corpo.get("modelo_base")
        if base:
            m = conferir(base, "ponto de partida do ajuste fino")
            info["modelo_base"] = dict(id=m["id"], nome=m["nome"], licenca_pesos=m["licenca_pesos"], classe=m["classe"],
                                       nota=m["nota"], repositorio=m["repositorio"],
                                       uso="pesos iniciais do treino nnU-Net (ajuste fino), em vez de treinar do zero")
        return etapas

    def adicionar_casos(self, pid, corpo):
        with trava(self.dados, "projetos"):
            return self._adicionar_casos(pid, corpo)

    def _adicionar_casos(self, pid, corpo):
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        permitidos = set(proj.get("acervos_permitidos", []))
        info = ler_json(proj["_pasta"] / "projeto.json")
        atuais = {(c["acervo"], c.get("original", c["id"])) for c in info["casos"]}
        novos = 0
        for c in corpo.get("casos", []):
            if permitidos and c["acervo"] not in permitidos:
                raise ValueError(f"O acervo {c['acervo']} não está entre os permitidos do projeto.")
            if (c["acervo"], c["id"]) not in atuais:
                info["casos"].append(self.novo_caso(c))
                atuais.add((c["acervo"], c["id"]))
                novos += 1
        conferir_casos(info["casos"])
        self.conferir_coorte(info)
        gravar_json(proj["_pasta"] / "projeto.json", info)
        self.trazer_guardadas(pid, [c["id"] for c in info["casos"][len(info["casos"]) - novos:]])
        return dict(adicionados=novos, total=len(info["casos"]))


    def lote_estado(self, pid):
        from forge_lote import etapas_do_projeto, nome_da_etapa, pendencias
        proj = self.projeto(pid)
        etapas = etapas_do_projeto(proj)
        fila = pendencias(proj, proj["_pasta"])
        casos_pendentes = len({c["id"] for c, _e in fila})
        rodando = self.rodando("lote_proc", proj["_pasta"], "lote")
        seg = pendencias(proj, proj["_pasta"], segmentar=True, forge=self) if proj.get("segmentacoes") else []
        return dict(motor=", ".join(nome_da_etapa(e) for e in etapas), etapas=[nome_da_etapa(e) for e in etapas],
                    segmentacao_pendente=len({c["id"] for c, _e in seg}),
                    licenca="licença de cada modelo na ficha da guia", pendentes=casos_pendentes, tarefas=len(fila),
                    rodando=rodando, local_suite=bool(achar_local_suite()), progresso=ler_json(proj["_pasta"] / "lote_guias.json"))

    def lote_iniciar(self, pid, casos=None, segmentar=False):
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        if casos and (not isinstance(casos, list) or not set(casos).issubset({c["id"] for c in proj.get("casos", [])})):
            raise ValueError("Seleção de casos inválida.")
        ls = achar_local_suite()
        if ls is None:
            raise ValueError("Instale a Local Suite: o lote usa os modelos abertos dela.")
        python = ls / "python" / "python.exe"
        extra = (["--segmentar"] if segmentar else []) + (["--casos", *casos] if casos else [])
        proc = self.lancar("lote_proc", proj["_pasta"], "lote",
                           [str(python), "-B", str(APP / "forge_lote.py"), "--dados", str(self.dados), "--projeto", pid, *extra],
                           proj["_pasta"] / "lote_guias.log", "Já há um lote rodando.")
        return dict(ok=True, pid=proc.pid)


    def fontes(self):
        """As fontes mapeadas em forge_fontes.json, com o que já está registrado nesta estação."""
        registrados = {a["id"]: a for a in self.acervos()}
        prog = ler_json(self.dados / "acervo" / "download.json", {}) or {}
        saida = []
        for f in ler_json(APP / "forge_fontes.json")["fontes"]:
            a = registrados.get(f["id"])
            saida.append(dict(f, registrado=bool(a), presente=bool(a and Path(a["raiz"]).is_dir()),
                              download=(prog.get("fontes") or {}).get(f["id"])))
        return saida

    def banco(self):
        """O Banco local: o que já está nesta estação, o que cada acervo traz e o que dá para baixar."""
        idx = indice(self.dados)
        meta = idx.get("acervos") or {}
        por_acervo = {}
        for i in idx.get("imagens", []):
            por_acervo.setdefault(i["acervo"], []).append(i)
        locais = []
        for a in self.acervos():
            imgs = por_acervo.get(a["id"], [])
            m = meta.get(a["id"]) or {}
            estruturas = m.get("estruturas") or sorted({e for i in imgs for e in (i.get("estruturas") or [])})
            locais.append(dict(id=a["id"], nome=a.get("nome", a["id"]), licenca=a.get("licenca"), classe_licenca=a.get("classe_licenca"),
                               formato=a.get("formato"), origem=a.get("origem", ""), presente=Path(a["raiz"]).is_dir(),
                               casos=m.get("casos", len(imgs)),
                               com_estruturas=m.get("com_estruturas", sum(1 for i in imgs if i.get("segmentacao_de_referencia"))),
                               estruturas=estruturas, n_estruturas=len(estruturas),
                               modalidades=m.get("modalidades") or sorted({i.get("modalidade", "TC") for i in imgs}),
                               topografias=sorted({x for i in imgs for x in i.get("topografias", [])}),
                               tamanho_bytes=m.get("tamanho_bytes") or a.get("tamanho_bytes"), fonte=a.get("fonte"),
                               atribuicao=a.get("atribuicao", "")))
        try:
            livre = shutil.disk_usage(self.dados).free
        except OSError:
            livre = None
        fontes = ler_json(APP / "forge_fontes.json")
        return dict(locais=locais, livre_bytes=livre, dados=str(self.dados), fontes=self.fontes(),
                    excluidos=fontes.get("excluidos", []), leia_me=fontes.get("_leia_me"),
                    transporte=self.transporte_estado(), download=self.download_estado(), importacao=self.importacao_estado(), indice_em=idx.get("gerado_em"))

    def importacao_estado(self):
        return dict(rodando=self.rodando("importar_proc", self.dados / "acervo", "importacao"), progresso=ler_json(self.dados / "acervo" / "importacao.json"))

    def importar_iniciar(self, corpo):
        pasta = Path(str(corpo.get("pasta") or "")).expanduser()
        nome = str(corpo.get("nome") or "").strip()
        if not pasta.is_absolute() or not pasta.is_dir():
            raise ValueError("Informe o caminho completo de uma pasta que exista.")
        if not nome:
            raise ValueError("Dê um nome ao acervo importado.")
        dados = self.dados.resolve()
        if pasta.resolve().is_relative_to(dados):
            raise ValueError("A pasta já está dentro da raiz de dados da The Forge.")
        self.lancar("importar_proc", self.dados / "acervo", "importacao",
                    [sys.executable, "-B", str(APP / "forge_importar.py"), "--dados", str(self.dados),
                     "--pasta", str(pasta), "--nome", nome, "--licenca", str(corpo.get("licenca") or "")],
                    self.dados / "acervo" / "importacao.log", "Já há uma importação rodando.")
        return dict(ok=True)

    def escolher_pasta(self):
        """Abre a caixa de seleção de pasta do Windows nesta estação e devolve o caminho escolhido."""
        script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; "
                  "$d=New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description='Selecione a pasta na estação ou no disco externo'; "
                  "$d.ShowNewFolderButton=$false; $f=New-Object System.Windows.Forms.Form -Property @{TopMost=$true}; "
                  "if($d.ShowDialog($f) -eq 'OK'){[Console]::Out.Write($d.SelectedPath)}")
        r = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", script], capture_output=True, timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return dict(pasta=r.stdout.decode("utf-8", "replace").strip())

    def download_estado(self):
        return dict(rodando=self.rodando("baixar_proc", self.dados / "acervo", "download"), progresso=ler_json(self.dados / "acervo" / "download.json"))

    def baixar_iniciar(self, corpo):
        conhecidas = {f["id"]: f for f in ler_json(APP / "forge_fontes.json")["fontes"]}
        ids = [i for i in corpo.get("fontes", []) if i in conhecidas and conhecidas[i]["tipo"] in ("zenodo", "tcia", "http")]
        if not ids:
            raise ValueError("Escolha uma fonte de download automático.")
        self.lancar("baixar_proc", self.dados / "acervo", "download",
                    [sys.executable, "-B", str(APP / "forge_baixar.py"), "--dados", str(self.dados), "--fontes", *ids],
                    self.dados / "acervo" / "download.log", "Já há um download rodando.")
        return dict(ok=True, fontes=ids)

    def bundle_offline(self, corpo):
        destino = Path(str(corpo.get("destino") or self.dados / "bundle_offline")).expanduser()
        if not destino.is_absolute():
            raise ValueError("Informe o caminho completo do destino.")
        if not any(Path(a["raiz"]).is_dir() for a in self.acervos()):
            raise ValueError("Nenhum acervo baixado nesta estação para levar.")
        return self._transporte("montar", pasta_local(destino))

    def instalar_offline(self, corpo):
        pasta = Path(str(corpo.get("pasta") or "")).expanduser()
        if not pasta.is_absolute() or not (pasta / "manifesto.json").is_file():
            raise ValueError("Selecione a pasta TheForge_Offline que contém manifesto.json.")
        return self._transporte("instalar", pasta_local(pasta))

    def transporte_estado(self):
        if not self.transporte["rodando"] and travada(self.dados / "acervo", "transporte"):
            return dict(rodando=True)
        return self.transporte

    def _rodar_pacote(self, modo, pasta):
        """Roda o pacote até o fim e devolve a última linha que ele escreveu. O tempo total depende do acervo e do disco externo;
        o que denuncia a parada é o registro deixar de crescer."""
        log = self.dados / "acervo" / "transporte.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "w", encoding="utf-8") as saida:
            proc = subprocess.Popen([sys.executable, "-B", "-u", str(APP / "forge_offline.py"), modo, str(self.dados), str(pasta)],
                                    stdout=saida, stderr=subprocess.STDOUT, cwd=str(APP), env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        visto, parado = 0, 0
        while True:
            try:
                codigo = proc.wait(timeout=self.PACOTE_PASSO_S)
                break
            except subprocess.TimeoutExpired:
                # GUARDA: conta as voltas, e não o relógio, para a estação suspensa não passar por pacote parado.
                tamanho = log.stat().st_size
                visto, parado = tamanho, 0 if tamanho != visto else parado + self.PACOTE_PASSO_S
                if parado >= self.PACOTE_PARADO_S:
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass
                    raise ValueError("O pacote offline parou de responder e foi encerrado. Confira o disco e tente de novo.")
        linhas = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        if codigo:
            raise ValueError((linhas or ["Falha no pacote."])[-1][:500])
        return linhas[-1]

    def _transporte(self, modo, pasta):
        def executar():
            try:
                self.transporte = dict(rodando=False, modo=modo, resultado=self._rodar_pacote(modo, pasta))
            except Exception as erro:
                self.transporte = dict(rodando=False, modo=modo, erro=str(erro))

        with self.lock:
            if self.transporte_estado()["rodando"] or self.download_estado()["rodando"] or self.importacao_estado()["rodando"]:
                raise ValueError("Aguarde a transferência de acervos em andamento.")
            self.transporte = dict(rodando=True, modo=modo)
            threading.Thread(target=executar, daemon=True).start()
        return dict(ok=True, destino=str(pasta))


    def conferir_origem(self, proj, caminho, acervo_caso):
        """Sala limpa por código: só lê dentro da pasta do caso no projeto ou da pasta do caso no acervo."""
        real = Path(caminho).resolve()
        for proibida in proj.get("fontes_proibidas", []):
            if real.is_relative_to(raiz_real(self.dados / proibida)):
                raise PermissionError(f"Fonte proibida pela sala limpa: {proibida}")
        if not any(real.is_relative_to(p) for p in (proj["_pasta"], raiz_real(acervo_caso), raiz_real(self.dados / "derivados"), raiz_real(self.dados / "anatomia"))):
            raise PermissionError(f"Arquivo fora do projeto e do acervo: {real.name}")
        return real

    def partes_da_versao(self, proj, pasta, acervo, imagem):
        """Tudo o que a abertura do caso leu, com uma marca de cada um. Quando alguma muda, o caso é lido de novo."""
        arquivos = {imagem, self.dados / "derivados/orgaos.json"}
        caso = next(c for c in proj["casos"] if c["id"] == pasta.name)
        arquivos.update(pasta_derivada(self.dados, caso["acervo"], caso.get("original", caso["id"])).glob("*.nii.gz"))
        arquivos.update(p for p in pasta.rglob("*") if p.is_file() and "historico" not in p.relative_to(pasta).parts
                        and p.name.endswith((".nii.gz", ".nii", ".json")))
        for g in proj.get("guias", []):
            if g.get("origem", "caso") not in ("caso", "derivado"):
                arquivos.add(dentro(acervo, g["arquivo"]))
        if isinstance(proj.get("regiao_trabalho"), str) and proj["regiao_trabalho"]:
            arquivos.add(dentro(acervo, proj["regiao_trabalho"]))
        partes = {}
        for p in arquivos:
            if p.is_file() and not p.name.startswith(EM_ESCRITA):
                st = p.stat()
                partes[str(p)] = (st.st_size, st.st_mtime_ns, st.st_ino)

        proprio = {k: v for k, v in proj.items() if k != "casos" and not k.startswith("_")}
        partes["projeto"] = (json.dumps([proprio, caso, self.acervo(caso["acervo"])], sort_keys=True, ensure_ascii=False, default=str),)
        return partes

    @staticmethod
    def versao_de(partes):
        h = hashlib.sha256()
        for p, marca in sorted(partes.items()):
            h.update(str((p, *marca)).encode())
        return h.hexdigest()

    def abrir_caso(self, pid, cid, eid=None, caixa=None):
        """O caso aberto, visto pela estrutura pedida. A TC, os órgãos e as guias são lidos uma vez para todas as estruturas.
        caixa é a região de trabalho que a tela já tem; sem ela vale a do caso."""
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        caso = next((c for c in proj.get("casos", []) if c["id"] == cid), None)
        if caso is None:
            raise ValueError("Caso fora do projeto.")
        editaveis = estruturas_editaveis(proj)
        est = next((e for e in editaveis if e["id"] == eid), None) if eid else (editaveis[0] if editaveis else None)
        if est is None:
            raise ValueError("Estrutura fora do projeto ou sem desenho a fazer.")
        ac, pasta_acervo, ct_path = self.imagem_caso(proj, caso)
        pasta = dentro(proj["_pasta"], Path("casos") / cid)
        versao = self.versao_de(self.partes_da_versao(proj, pasta, pasta_acervo, ct_path))
        with self.lock:
            base = self.abertos.get((pid, cid))
        # GUARDA: a região de trabalho cresce quando um desenho novo passa dela. Quem já está com o caso na tela manda a que tem, e a
        # máscara é lida e gravada por essa: pela região nova ela cairia no lugar errado.
        if not base or base["versao"] != versao or base["meta"]["caixa"] != (caixa or base["natural"]):
            base = self._ler_caso(proj, caso, editaveis, ac, pasta_acervo, ct_path, pasta, versao, caixa)
            if self.versao_de(self.partes_da_versao(self.projeto(pid), pasta, pasta_acervo, ct_path)) != versao:
                raise Conflito("O caso mudou durante a abertura. Reabra a estrutura.")
            with self.lock:
                self.abertos = {(pid, cid): base}
        if not eid:
            est = next((e for e in editaveis if not base["estruturas"][e["id"]].get("erro")), est)
        return self._ver_estrutura(base, est, proj)

    def _ler_estrutura(self, proj, caso, pasta, est, ler_mascara, sha_tc):
        """Partida, camada em curso e fichas de uma estrutura.
        partida = referência da ficha e do DSC: revisão anterior > rascunho de IA > vazio.
        A camada carregada é o rascunho em curso, quando existe; senão, a própria partida."""
        arqs = arquivos_da_estrutura(proj, est)
        gravada = marca_da_gravacao(pasta, arqs)
        partida_rel = self.partida_da_estrutura(proj, pasta, caso, est)
        g = gravado(pasta, est, arqs)
        em_curso = g["em_curso"]
        registro = em_curso or g["ficha"]
        if registro.get("sha256_tc") and registro["sha256_tc"] != sha_tc:
            raise Conflito("A imagem mudou desde a gravação. Confira a origem antes de editar.")
        if registro.get("sha256") and not g["rascunho" if em_curso else "revisao"]:
            raise Conflito("A máscara diverge da ficha. Recupere a versão conferida.")
        partida, inicial = dict(tipo="vazio"), None

        de_onde = (em_curso or {}).get("partida") or {}
        do_zero = de_onde.get("tipo") == "vazio"
        for tipo, arq, rel in (("revisao_anterior", g["revisao"] or pasta / arqs["revisao"], arqs["revisao"]),
                               ("rascunho_ia", not do_zero and partida_rel and pasta / partida_rel, partida_rel)):
            if arq and arq.is_file():
                inicial = ler_mascara(arq)[0] > 0
                partida = dict(tipo=tipo, arquivo=rel.replace("\\", "/"), sha256=sha_do_arquivo(arq))
                if tipo == "rascunho_ia" == de_onde.get("tipo") and de_onde.get("sha256") not in (None, partida["sha256"]):
                    partida, inicial = dict(de_onde, substituida=True), None
                break
        carregada = ler_mascara(g["rascunho"])[0] > 0 if g["rascunho"] else inicial
        autoria = autoria_da_partida(pasta, partida_rel)
        if autoria is None and partida_rel and partida_rel.startswith("segmentacao/"):
            fs = ler_json(pasta / Path(partida_rel).parent / "ficha.json", {})
            autoria = dict(desenho=f"{fs.get('motor') or Path(partida_rel).parent.name}, segmentação automática"
                           + (" com acabamento da Local Suite" if fs.get("pos_processamento") else ""), revisao_medica="pendente")
        codigo = (ler_json(pasta / arqs["codigo_rascunho"], {}) if g["vivo"] else {}) or ler_json(pasta / arqs["codigo"], {})
        return dict(est=est, arqs=arqs, gravada=gravada, caixa=registro.get("caixa"), partida=partida, inicial=inicial, carregada=carregada, autoria=autoria,
                    em_curso=em_curso, revisao_anterior=g["ficha"] or None, partida_rel=partida_rel,
                    primeira_partida=codigo.get("primeira_partida") or codigo.get("partida") or partida,
                    passos=codigo.get("passos") or [], comentarios=codigo.get("comentarios") or {})

    def _ler_caso(self, proj, caso, editaveis, ac, pasta_acervo, ct_path, pasta, versao, caixa_da_tela=None):
        ct = nib.load(str(ct_path))
        para_ras = nib.orientations.io_orientation(ct.affine)
        inversa = nib.orientations.ornt_transform(nib.orientations.axcodes2ornt(("R", "A", "S")), para_ras)
        aff_ras = ct.affine @ nib.orientations.inv_ornt_aff(para_ras, ct.shape)
        esp = nib.affines.voxel_sizes(aff_ras)
        sha_tc = sha_do_arquivo(ct_path)

        def ras(arr):
            return nib.orientations.apply_orientation(np.asarray(arr), para_ras)

        def ler_mascara(caminho):
            real = self.conferir_origem(proj, caminho, pasta_acervo)
            img = nib.load(str(real))
            if img.shape != ct.shape or not np.allclose(img.affine, ct.affine, atol=1e-4, rtol=0):
                raise ValueError(f"{real.name} fora da grade da TC.")
            return ras(np.asarray(img.dataobj)), real

        estruturas = {}
        for e in editaveis:
            try:
                estruturas[e["id"]] = self._ler_estrutura(proj, caso, pasta, e, ler_mascara, sha_tc)
            except (Conflito, ValueError, OSError) as erro:
                estruturas[e["id"]] = dict(est=e, erro=erro, carregada=None)

        orgaos, rotulos, inicio, marcos = [], None, None, {}
        derivada = pasta_derivada(self.dados, ac["id"], caso.get("original", caso["id"]))
        if (derivada / "orgaos.nii.gz").is_file():
            rotulos = ler_mascara(derivada / "orgaos.nii.gz")[0].astype(np.uint8)
            por_corte = np.array([np.bincount(rotulos[:, :, z].ravel(), minlength=256) for z in range(rotulos.shape[2])])
            presentes = por_corte.sum(axis=0)
            acesos, travados = set(proj.get("orgaos_visiveis") or []), set(proj.get("orgaos_travados") or [])
            contexto, fora_do_3d = set(proj.get("orgaos_contexto_3d") or []), set(proj.get("orgaos_fora_do_3d") or [])
            ocultos = set(proj.get("orgaos_ocultos") or [])
            for valor, o in sorted((ler_json(self.dados / "derivados/orgaos.json", {}) or {}).items(), key=lambda kv: int(kv[0])):
                if presentes[int(valor)] and o["chave"] not in ocultos:
                    orgaos.append(dict(rotulo=int(valor), id=f"orgao:{o['chave']}", nome=o["nome"], cor=o["cor"], grupo=o.get("grupo", "Órgãos"),
                                       visivel=o["chave"] in acesos, travado=o["chave"] in travados,
                                       em_3d="contexto" if o["chave"] in contexto else "nao" if o["chave"] in fora_do_3d else "",
                                       ml=round(float(presentes[int(valor)]) * float(np.prod(esp)) / 1000, 1)))

            por_chave = {o["id"].partition(":")[2]: o["rotulo"] for o in orgaos}
            for o in orgaos:
                if o["id"].partition(":")[2] in (proj.get("marcos") or []):
                    cortes = np.flatnonzero(por_corte[:, o["rotulo"]])
                    marcos[o["nome"]] = (int(cortes[0]), int(cortes[-1]) + 1)
            perto = next((por_chave[c] for c in proj.get("inicio_em") or [] if c in por_chave), None)
            if perto is not None:
                inicio = [int((f.start + f.stop) // 2) for f in bancada.caixa_de(rotulos == perto)]

        guias, mapas, lidas = [], [], []
        bit = 1
        for g in proj.get("guias", []):
            caminho = {"caso": pasta, "derivado": derivada}.get(g.get("origem", "caso"), pasta_acervo) / g["arquivo"]
            if not caminho.is_file():
                continue
            arr, real = ler_mascara(caminho)
            for valor, rot in g.get("rotulos", {"1": dict(nome=g["nome"], cor=g.get("cor", "#8fb3ff"), visivel=g.get("visivel", True))}).items():
                if bit > 15:
                    break
                mapas.append((bit, arr == int(valor) if g.get("rotulos") else arr > 0))
                guias.append(dict(bit=bit, id=f"{g['id']}:{valor}", nome=rot["nome"], cor=rot["cor"],
                                  fonte=g.get("fonte", g["id"]), visivel=rot.get("visivel", True)))
                bit += 1
            lidas.append(dict(id=g["id"], sha256=sha_do_arquivo(real)))


        mostrados = {e.get("partida_rel") for e in estruturas.values()}
        for outra in estruturas_do_projeto(proj):
            if outra["id"] in estruturas or bit > 15:
                continue
            g, rel = gravado(pasta, outra, arquivos_da_estrutura(proj, outra)), self.partida_da_estrutura(proj, pasta, caso, outra)
            forma_dela, arq = next(((t, a) for t, a in (("em edição", g["rascunho"]), ("revisada", g["revisao"]), ("rascunho de IA", rel and pasta / rel)) if a), (None, None))
            if not arq:
                continue
            arr, _real = ler_mascara(arq)
            mapas.append((bit, arr > 0))
            mostrados.add(rel)
            guias.append(dict(bit=bit, id=f"estrutura:{outra['id']}", nome=outra["nome"], cor=outra["cor"], visivel=True, fonte="estrutura do projeto, " + forma_dela))
            bit += 1

        segs = []
        for ficha_seg in sorted((pasta / "segmentacao").glob("*/ficha.json")):
            fs = ler_json(ficha_seg, {})
            if not fs.get("tarefa"):
                continue
            for arq in sorted(ficha_seg.parent.glob("*.nii.gz")):
                nome = (fs.get("estruturas", {}).get(arq.name[:-7]) or {}).get("nome")
                if not nome or not self.segmentacao_valida(proj, caso, fs["tarefa"], [nome]):
                    continue
                rel = str(arq.relative_to(pasta)).replace("\\", "/")
                if rel not in mostrados:
                    segs.append((arq, fs))
        for n, (arq, fs) in enumerate(segs):
            if bit > 15:
                break
            arr, _real = ler_mascara(arq)
            mapas.append((bit, arr > 0))
            nome_arq = arq.name[:-7]
            info_est = (fs.get("estruturas") or {}).get(nome_arq) or {}
            guias.append(dict(bit=bit, id=f"seg:{arq.parent.name}:{nome_arq}", nome=info_est.get("nome") or nome_arq, cor=CORES[n % len(CORES)],
                              fonte=f"{fs.get('motor') or arq.parent.name}, segmentação automática" + (" com acabamento" if fs.get("pos_por_estrutura", {}).get(info_est.get("nome"), fs.get("pos_processamento")) else ""),
                              visivel=len(segs) <= 6))
            bit += 1

        do_projeto = {slug(e["nome"]) for e in estruturas_do_projeto(proj)}
        guardadas = [dict(g, cor=g["cor"] or CORES[n % len(CORES)]) for n, g in enumerate(anatomia.camadas(
            self.dados, ac["id"], caso.get("original", caso["id"]), {o["id"].partition(":")[2] for o in orgaos}, do_projeto))]


        ref, margens = None, [MARGEM_TRABALHO_MM] * 6
        if isinstance(proj.get("regiao_trabalho"), dict):

            quais = [o["rotulo"] for o in orgaos if o["id"].partition(":")[2] in proj["regiao_trabalho"]["orgaos"]]
            if quais:
                ref = np.isin(rotulos, quais)
                por_lado = bancada.seis_lados(proj["regiao_trabalho"].get("margem_mm", MARGEM_TRABALHO_MM))
                margens = [por_lado[lado] for lado in ("esquerda", "direita", "tras", "frente", "baixo", "cima")]
        elif proj.get("regiao_trabalho"):
            caminho, valores = referencia_caso(self.dados, ac, caso, proj["regiao_trabalho"])
            if caminho and caminho.is_file():
                ref, _ = ler_mascara(caminho)
                ref = np.isin(ref, valores) if valores else ref > 0
        forma = np.asarray(para_ras_forma(ct.shape, para_ras))
        caixa = [(0, int(n)) for n in forma]
        if ref is not None and ref.any():
            m = np.ceil(np.reshape(margens, (3, 2)) / esp[:, None]).astype(int).tolist()

            pouco = np.ceil(40 / esp).astype(int)
            nova = [(max(0, f.start - a), min(int(n), f.stop + b)) for f, (a, b), n in zip(bancada.caixa_de(ref), m, forma)]
            caixa = [(a, b) if b - a >= k else inteira for (a, b), k, inteira in zip(nova, pouco, caixa)]
        # GUARDA: a caixa é a mesma para todas as estruturas do caso; se dependesse da que está aberta, a máscara de uma
        # seria gravada no lugar errado depois de trocar de estrutura sem reabrir a TC. E ela não encolhe: quem apagou o que
        # passava da região ainda pode querer desenhar ali.
        folga = np.ceil(FOLGA_DO_DESENHO_MM / esp).astype(int)
        for e in estruturas.values():
            limites = [bancada.caixa_de(e["carregada"], folga) if e["carregada"] is not None else None]
            sugerida = None if e.get("erro") else sugestao_nova(pasta, e["est"], e["arqs"])[1]
            if sugerida:
                try:
                    limites.append(bancada.caixa_de(ler_mascara(sugerida)[0] > 0, folga))
                except (ValueError, OSError):
                    pass
            for outra in (*([(f.start, f.stop) for f in c] if c else None for c in limites), e.get("caixa")):
                if outra:
                    caixa = [(min(a, max(int(c), 0)), max(b, min(int(d), int(n)))) for (a, b), (c, d), n in zip(caixa, outra, forma)]
        natural = [list(par) for par in caixa]
        if caixa_da_tela:
            if any(not 0 <= a < b <= n for (a, b), n in zip(caixa_da_tela, forma)):
                raise Conflito("A grade desta TC mudou. Reabra a estrutura.")
            caixa = [(int(a), int(b)) for a, b in caixa_da_tela]
        corte = tuple(slice(a, b) for a, b in caixa)
        vol = np.clip(np.asarray(ras(ct.dataobj)[corte], dtype=np.float32), -32768, 32767).astype("<i2")
        camadas = np.zeros(vol.shape, dtype="<u2")
        for b, m in mapas:
            camadas |= (m[corte].astype("<u2") << b)
        meta = dict(projeto=proj["id"], nome_projeto=proj.get("nome", proj["id"]), caso=caso["id"], original=caso.get("original", caso["id"]), versao=versao,
                    sha256_tc=sha_tc, inicio=inicio,
                    acervo=ac["nome"], licenca_acervo=ac.get("licenca"),
                    forma=[int(s) for s in vol.shape], espacamento=[float(e) for e in esp],
                    caixa=[list(par) for par in caixa], forma_total=[int(s) for s in forma], guias=guias, orgaos=orgaos,
                    guardadas=[{k: g[k] for k in ("id", "nome", "cor", "ml", "fonte")} for g in guardadas],
                    sala_limpa=proj.get("sala_limpa", False), janela=proj.get("janela_inicial", dict(largura=800, nivel=200)),
                    reparte=[i for i in proj.get("reparte", []) if i in estruturas],
                    revisor=self.cfg["revisor"], item=resumo_do_item(item_do_indice(self.dados, ac["id"], caso.get("original", caso["id"])), caso))

        tela = para_tela(vol)
        return dict(meta=meta, versao=versao, natural=natural, vol=tela, volume=np.frombuffer(tela, "<i2").reshape(vol.shape[::-1]).transpose(2, 1, 0),
                    bits=camadas, mapa=rotulos, marcos=marcos, ler_mascara=ler_mascara, ct=ct, aff_ras=aff_ras, inversa=inversa, corte=corte, forma=tuple(int(s) for s in forma),
                    pasta=pasta, imagem=ct_path, acervo=pasta_acervo, sha256_tc=sha_tc, caso=caso, estruturas=estruturas, guias_proj=lidas,
                    guardadas={g["id"]: g for g in guardadas})

    def _ver_estrutura(self, base, est, proj):
        """O caso aberto com uma das estruturas em edição: o que o editor recebe e o que o salvar confere."""
        e = base["estruturas"][est["id"]]
        if e.get("erro"):
            raise e["erro"]
        lista = []
        todas = [o["est"] for o in base["estruturas"].values()]
        podem = relacoes(todas)[1]
        for o in base["estruturas"].values():
            if o.get("erro"):
                lista.append(dict(id=o["est"]["id"], nome=o["est"]["nome"], cor=o["est"]["cor"], estado="invalido", erro=str(o["erro"])))
                continue
            c = o["em_curso"]
            ultima = c or o["revisao_anterior"] or {}
            lista.append(dict(id=o["est"]["id"], nome=o["est"]["nome"], cor=o["est"]["cor"], ajuda=o["est"].get("ajuda", ""), pincel_mm=o["est"].get("pincel_mm"), gravada=o["gravada"],
                              relacionadas=[x["id"] for x in todas if frozenset((int(x["valor"]), int(o["est"]["valor"]))) in podem], livre_em=o["est"].get("livre_em") or [],
                              dentro_de=o["est"].get("dentro_de"),
                              **self.estado_estrutura(proj, base["pasta"], base["caso"], o["est"]), tem=o["carregada"] is not None and bool(o["carregada"].any()),
                              partida=o["partida"], do_zero=o["primeira_partida"]["tipo"] == "vazio", autoria=o["autoria"], rascunho_em_curso=bool(c), minutos_anteriores=float(ultima.get("minutos_ativos") or 0),
                              observacoes=ultima.get("observacoes") or "", revisao_anterior=o["revisao_anterior"], passos=o["passos"], comentarios=o["comentarios"]))
        esta = next(x for x in lista if x["id"] == est["id"])
        ids = [c["id"] for c in proj["casos"]]
        n = ids.index(base["caso"]["id"])
        vizinhos = dict(posicao=n + 1, total=len(ids), anterior=ids[n - 1] if n else None, proximo=ids[n + 1] if n + 1 < len(ids) else None)
        meta = dict(base["meta"], casos=ids, vizinhos=vizinhos, editavel=dict(nome=est["nome"], cor=est["cor"], id=est["id"]), estrutura=est["id"], estruturas=lista,
                    **{k: esta[k] for k in ("partida", "autoria", "rascunho_em_curso", "minutos_anteriores", "observacoes", "revisao_anterior")})
        return Aberto(base, proj=proj, meta=meta, carregada=e["carregada"], inicial=e["inicial"], est=est, arqs=e["arqs"])

    def camada_do_caso(self, aberto, nome, regiao=None):
        """A máscara de um órgão, guia ou estrutura, pelo nome que vale em qualquer caso do projeto. None quando o caso não tem.
        regiao são fatias da TC inteira, no lugar da região de trabalho; a guia só existe dentro desta."""
        tipo, _, resto = str(nome or "").partition(":")
        regiao = regiao or aberto["corte"]
        if tipo == "orgao":
            o = next((o for o in aberto["meta"]["orgaos"] if o["id"] == nome), None)
            return aberto["mapa"][regiao] == o["rotulo"] if o else None
        if tipo == "editavel":
            e = aberto["estruturas"].get(resto)
            return e["carregada"][regiao] if e and e.get("carregada") is not None else None
        if tipo in ("guardada", "publicada"):
            g = aberto["guardadas"].get(nome)
            return aberto["ler_mascara"](g["arquivo"])[0][regiao] == g["valor"] if g else None
        g = next((g for g in aberto["meta"]["guias"] if g["id"] == nome), None)
        return bancada.levar((aberto["bits"] >> g["bit"]) & 1 > 0, aberto["corte"], regiao) if g else None

    def sugestao_do_caso(self, aberto, sha256=None):
        """A sugestão do código para a estrutura em edição, na região de trabalho. sha256 é o da que a tela anunciou."""
        ficha, arq = sugestao_guardada(aberto["pasta"], aberto["est"])
        if not ficha or sha256 and ficha["sha256"] != sha256:
            raise Conflito("A sugestão do código mudou depois de aberta. Reabra o caso para ver a de agora.")
        return aberto["ler_mascara"](arq)[0][aberto["corte"]] > 0

    def camada_com_margem(self, aberto, nome, margem):
        """A camada com a margem de uma operação, contada também do que fica logo fora da região de trabalho."""
        sp, corte = aberto["meta"]["espacamento"], aberto["corte"]
        maior = max(abs(v) for v in bancada.margens(margem).values())
        folga = [int(np.ceil(maior / s)) + 2 for s in sp]
        larga = tuple(slice(max(c.start - f, 0), min(c.stop + f, n)) for c, f, n in zip(corte, folga, aberto["forma"])) if maior else corte
        m = self.camada_do_caso(aberto, nome, larga)
        return None if m is None else bancada.levar(bancada.expandir(m, sp, margem), larga, corte)

    def uniao_das_camadas(self, aberto, nomes):
        """Várias camadas juntas, com os órgãos numa passada só. A que o caso não tem não conta."""
        rotulo, nomes = {o["id"]: o["rotulo"] for o in aberto["meta"]["orgaos"]}, list(nomes)
        tabela = np.zeros(256, bool)
        tabela[[rotulo[n] for n in nomes if n in rotulo]] = True
        total = tabela[aberto["mapa"][aberto["corte"]]] if aberto["mapa"] is not None else np.zeros(aberto["meta"]["forma"], bool)
        for n in nomes:
            m = None if str(n).startswith("orgao:") else self.camada_do_caso(aberto, n)
            if m is not None:
                total |= m
        return total

    def nome_da_camada(self, aberto, nome):
        todas = aberto["meta"]["orgaos"] + aberto["meta"]["guias"] + aberto["meta"]["guardadas"] + [dict(id="editavel:" + e["id"], nome=e["nome"]) for e in aberto["meta"]["estruturas"]]
        return next((c["nome"] for c in todas if c["id"] == nome), str(nome))

    def camadas_do_estudo(self, aberto, regiao, menos=None):
        """(nome, máscara) de cada órgão e guia do caso, um por vez: juntos não cabem na memória."""
        for c in aberto["meta"]["orgaos"] + aberto["meta"]["guias"]:
            yield c["nome"], self.camada_do_caso(aberto, c["id"], regiao)
        for e in aberto["estruturas"].values():
            if e["est"]["id"] != menos and e.get("carregada") is not None:
                yield e["est"]["nome"], e["carregada"][regiao]

    def inteira(self, aberto, local):
        """A máscara da tela na grade da TC inteira. Fora da região de trabalho fica o que o médico já gravou. O rascunho automático que
        chegou com a TC aberta não conta: a tela não o mostrou."""
        e = aberto["estruturas"][aberto["est"]["id"]]
        dele = aberto["carregada"] is not None and (e["em_curso"] or e["revisao_anterior"])
        cheio = aberto["carregada"].astype(np.uint8, copy=True) if dele else np.zeros(aberto["forma"], np.uint8)
        cheio[aberto["corte"]] = local
        return cheio

    def com_a_partida_da_tela(self, aberto, vista):
        """O caso com a partida que a tela mostrou. O rascunho automático pode chegar, ou ser refeito, com a TC aberta: o desenho não
        nasceu dele, e a ficha diz de onde nasceu."""
        agora, eid = aberto["meta"]["partida"], aberto["est"]["id"]
        if not isinstance(vista, dict) or vista.get("tipo") not in ("vazio", "rascunho_ia", "revisao_anterior") or vista.get("sha256") == agora.get("sha256"):
            return aberto
        partida, e = {k: str(vista[k]) for k in ("tipo", "arquivo", "sha256") if vista.get(k)}, aberto["estruturas"][eid]
        do_zero = partida["tipo"] == "vazio"
        if not do_zero:

            partida["substituida"] = True
        e = dict(e, partida=partida, primeira_partida=partida if e["primeira_partida"] == agora else e["primeira_partida"])
        return Aberto(aberto, meta=dict(aberto["meta"], partida=partida, **(dict(autoria=None) if do_zero else {})),
                      inicial=None, estruturas=dict(aberto["estruturas"], **{eid: e}))

    def estudar(self, aberto, cheio):
        """As medidas do desenho, com os vizinhos e os níveis contados na TC inteira. A comparação é com o rascunho automático, mesmo
        quando se continua de uma revisão: o que interessa ao projeto é o que o médico muda no que o computador propôs."""
        e, sp = aberto["estruturas"][aberto["est"]["id"]], aberto["meta"]["espacamento"]
        partida = aberto["inicial"]
        if e["partida"]["tipo"] == "revisao_anterior":
            try:
                partida = aberto["ler_mascara"](aberto["pasta"] / e["partida_rel"])[0] > 0 if e["partida_rel"] else None
            except (ValueError, OSError):
                partida = None
        folga = np.ceil(bancada.VIZINHO_MAX_MM / np.asarray(sp)).astype(int)
        regiao = bancada.caixa_de(cheio if partida is None else cheio | partida, folga) or aberto["corte"]
        return bancada.estudar(cheio[regiao], None if partida is None else partida[regiao], bancada.levar(aberto["volume"], aberto["corte"], regiao), sp,
                               lambda: self.camadas_do_estudo(aberto, regiao, aberto["est"]["id"]), aberto["marcos"], regiao[2].start)

    def estudo_do_caso(self, pid, cid, bruto, eid=None, caixa=None):
        aberto = self.abrir_caso(pid, cid, eid, caixa)
        return self.estudar(aberto, self.inteira(aberto, self.mascara_recebida(aberto, bruto)) > 0)

    def aplicar_passo(self, aberto, m, passo, z0=0):
        return bancada.operar(m, passo, None, aberto["meta"]["espacamento"], z0, lambda nomes: self.uniao_das_camadas(aberto, nomes),
                              lambda nome, margem: self.camada_com_margem(aberto, nome, margem))

    def operar(self, pid, cid, bruto, eid=None, caixa=None):
        """Um passo do código sobre a máscara que está na tela. Nada é gravado: quem grava é o salvar."""
        aberto = self.abrir_caso(pid, cid, eid, caixa)
        local, extra = self.separar_corpo(aberto, bruto)
        return para_tela(self.aplicar_passo(aberto, local > 0, extra.get("passo") or {}, aberto["meta"]["caixa"][2][0]).astype(np.uint8))

    def separar_corpo(self, aberto, bruto):
        """O corpo do pedido: a máscara e, depois dela, um texto JSON com o resto."""
        n = int(np.prod(aberto["meta"]["forma"]))
        extra = json.loads(bruto[n:].decode("utf-8")) if len(bruto) > n else {}
        return self.mascara_recebida(aberto, bruto[:n]), extra

    def montar_codigo(self, aberto, cheio, extra, status, estudo=None):
        """O desenho como código: os passos dados, o que entrou e o que saiu em relação à partida, corte a corte, e as medidas."""
        ini = aberto["inicial"] if aberto["inicial"] is not None else np.zeros(aberto["forma"], bool)
        novo, partida = cheio > 0, aberto["meta"]["partida"]
        return dict(esquema=bancada.ESQUEMA, projeto=aberto["meta"]["projeto"], caso=aberto["meta"]["caso"], original=aberto["meta"]["original"],
                    acervo=aberto["caso"]["acervo"], estrutura=dict(id=aberto["est"]["id"], nome=aberto["est"]["nome"]), status=status,
                    revisor=self.cfg["revisor"], em=datetime.now().isoformat(timespec="seconds"), editor=f"The Forge {VERSAO}",
                    sha256_tc=aberto["sha256_tc"], grade=dict(orientacao="RAS", forma=list(aberto["forma"]), espacamento_mm=aberto["meta"]["espacamento"],
                                                             matriz=[[float(v) for v in linha] for linha in aberto["aff_ras"]]),
                    partida=partida, primeira_partida=aberto["estruturas"][aberto["est"]["id"]]["primeira_partida"],
                    passos=(extra.get("passos") or [])[-5000:], comentarios=extra.get("comentarios") or {},
                    faixas="z: [[y, x, quantos], ...] na grade acima",
                    diferencas=None if partida.get("substituida") else dict(incluir=bancada.faixas(novo & ~ini), retirar=bancada.faixas(ini & ~novo)),
                    estudo=estudo)

    def acordo_em_dia(self, aberto, cheio):
        """Refaz a conta da sugestão diante do desenho que acabou de ser gravado."""
        ficha, arq = sugestao_guardada(aberto["pasta"], aberto["est"])
        if ficha:
            novo = acordo(aberto["ler_mascara"](arq)[0] > 0, cheio > 0, float(np.prod(aberto["meta"]["espacamento"])) / 1000)
            gravar_json(aberto["pasta"] / f"sugestao/ficha_{aberto['est']['id']}.json", dict(ficha, acordo=novo))

    def dispensar_sugestao(self, pid, cid, eid, sha256):
        """O médico já viu esta sugestão: ela sai da tela e da lista. O arquivo fica, e a próxima diferente aparece."""
        with trava(self.dados, "revisao"):
            aberto = self.abrir_caso(pid, cid, eid)
            ficha, _ = sugestao_guardada(aberto["pasta"], aberto["est"])
            if not ficha or ficha["sha256"] != sha256:
                raise Conflito("A sugestão do código mudou depois de aberta. Reabra o caso para ver a de agora.")
            gravar_json(aberto["pasta"] / f"sugestao/ficha_{aberto['est']['id']}.json", dict(ficha, dispensada=sha256))
            with self.lock:
                self.abertos.clear()
        return dict(ok=True)

    @staticmethod
    def do_codigo(extra):
        """As partes do desenho que o médico trouxe da sugestão do código, para a ficha dizer de onde elas vieram."""
        campos = ("toda", "plano", "cortes", "incluidos", "retirados", "sugestao")
        partes = [{k: p[k] for k in campos if k in p} for p in extra.get("passos") or [] if p.get("op") == "sugestao"]
        return dict(do_codigo=partes) if partes else {}

    def estudo_do_projeto(self, pid, eid):
        """As medidas de todos os desenhos do médico numa estrutura, juntas."""
        proj = self.projeto(pid)
        est = next((e for e in estruturas_editaveis(proj) if e["id"] == eid), None)
        if est is None:
            raise ValueError("Estrutura fora do projeto.")
        estudos, casos = [], []
        for c in proj.get("casos", []):
            pasta = dentro(proj["_pasta"], Path("casos") / c["id"])
            arqs = arquivos_da_estrutura(proj, est)
            codigo, ficha = ler_json(pasta / arqs["codigo"], {}), ler_json(pasta / arqs["ficha"], {})
            if codigo.get("estudo") and codigo.get("status") == "revisado" and codigo.get("sha256_mascara") == ficha.get("sha256"):
                estudos.append(codigo["estudo"])
                casos.append(c.get("original", c["id"]))
        return dict(projeto=pid, estrutura=dict(id=est["id"], nome=est["nome"]), originais=casos, **bancada.agregar(estudos))

    def regiao_da_receita(self, aberto, cheio, passos):
        """A região de trabalho da TC, alargada para caber o desenho de partida, o que a receita soma e as margens dela: ninguém está
        olhando a tela para ver um corte reto no limite."""
        inteira = tuple(slice(0, n) for n in aberto["forma"])
        soma = np.sum([max(abs(v) for v in bancada.margens(p.get("margem_mm")).values()) for p in passos])
        folga = np.ceil(soma / np.asarray(aberto["meta"]["espacamento"])).astype(int) + 2
        caixa = aberto["meta"]["caixa"]
        for m in [cheio] + [self.camada_do_caso(aberto, p.get("estrutura"), inteira) for p in passos if p.get("operacao") == "somar"]:
            limites = bancada.caixa_de(m, folga) if m is not None else None
            if limites:
                caixa = [[min(a, f.start), max(b, f.stop)] for (a, b), f in zip(caixa, limites)]
        return caixa

    def aplicar_receita(self, pid, corpo):
        with trava(self.dados, "projetos"):
            return self._aplicar_receita(pid, corpo)

    def _aplicar_receita(self, pid, corpo):
        """Repete as operações de um caso nos outros, como rascunho. Cada TC parte do mesmo tipo de partida do caso de origem:
        do próprio rascunho automático ou do zero. Onde já há desenho ou revisão, não mexe."""
        eid, passos = corpo.get("estrutura"), [p for p in corpo.get("passos") or [] if p.get("operacao")]
        if not passos:
            raise ValueError("Este desenho não tem operação para repetir. Pincel e lápis valem só para a TC em que foram usados.")
        proj = self.projeto(pid)
        info = ler_json(proj["_pasta"] / "projeto.json")
        origem, do_zero = corpo.get("origem"), corpo.get("do_zero")
        if do_zero is None:
            do_zero = not origem or self.abrir_caso(pid, origem, eid)["estruturas"][eid]["primeira_partida"]["tipo"] == "vazio"
        quero, feitos, pulados = set(corpo.get("casos") or []), [], []
        for c in info["casos"]:
            if c["id"] == origem or quero and c["id"] not in quero:
                continue
            try:
                aberto = self.abrir_caso(pid, c["id"], eid)
                e = aberto["estruturas"][eid]
                if e["em_curso"] or e["revisao_anterior"]:
                    pulados.append(dict(caso=c["id"], motivo="já tem desenho"))
                    continue
                rel = f"automatico/{nome_de_arquivo(aberto['est']['nome'])}_receita.nii.gz"
                rel_ficha = f"automatico/ficha_{eid}_receita.json"
                atual = e["partida"].get("arquivo")

                base = ler_json(aberto["pasta"] / rel_ficha, {}).get("partiu_de") if atual == rel else atual
                cheio = np.zeros(aberto["forma"], bool)
                if not do_zero:
                    if not base:
                        raise ValueError("sem rascunho de partida")
                    cheio = aberto["ler_mascara"](aberto["pasta"] / base)[0] > 0
                aberto = self.abrir_caso(pid, c["id"], eid, self.regiao_da_receita(aberto, cheio, passos))
                m = cheio[aberto["corte"]]
                for p in passos:

                    m = self.aplicar_passo(aberto, m, {k: v for k, v in p.items() if k != "cortes"})
                if not m.any():
                    raise ValueError("a receita não deixou nenhum voxel")
                cheio = cheio.astype(np.uint8)
                cheio[aberto["corte"]] = m
                self.gravar_nifti(aberto, cheio, aberto["pasta"] / rel)
                gravar_json(aberto["pasta"] / rel_ficha,
                            dict(arquivo=Path(rel).name, status="rascunho", passos=passos, copiada_de=origem, partiu_de=base, do_zero=bool(do_zero),
                                 em=datetime.now().isoformat(timespec="seconds"),
                                 autoria=dict(desenho=f"Receita de {self.cfg['revisor']} repetida pela The Forge {VERSAO}", revisao_medica="pendente")))
                if aberto["est"].get("legado"):
                    c["partida"] = rel
                else:
                    c.setdefault("partidas", {})[eid] = rel
                feitos.append(c["id"])
            except (ValueError, OSError, KeyError) as erro:
                pulados.append(dict(caso=c["id"], motivo=str(erro)))
        if feitos:
            gravar_json(proj["_pasta"] / "projeto.json", info)
        with self.lock:
            self.abertos.clear()
        return dict(feitos=feitos, pulados=pulados)

    def gravar_nifti(self, aberto, cheio, destino):
        img = nib.Nifti1Image(nib.orientations.apply_orientation(cheio, aberto["inversa"]).astype(np.uint8), aberto["ct"].affine)
        img.set_data_dtype(np.uint8)
        gravar_atomico(destino, lambda p: nib.save(img, str(p)), ".nii.gz")

    def pacote_do_caso(self, pid, cid):
        """Os NIfTI e os códigos do caso num zip, na forma mais adiantada de cada estrutura. A sugestão do código vai em pasta própria."""
        import io
        import zipfile
        proj = self.projeto(pid)
        caso = next((c for c in proj.get("casos", []) if c["id"] == cid), None)
        if caso is None:
            raise ValueError("Caso fora do projeto.")
        pasta = dentro(proj["_pasta"], Path("casos") / cid)
        saida = io.BytesIO()
        with zipfile.ZipFile(saida, "w", zipfile.ZIP_STORED) as z:
            for est in estruturas_editaveis(proj):
                arqs, nome = arquivos_da_estrutura(proj, est), nome_de_arquivo(est["nome"])
                g, partida = gravado(pasta, est, arqs), self.partida_da_estrutura(proj, pasta, caso, est)
                for estado, masc, cod in (("rascunho", g["rascunho"], arqs["codigo_rascunho"]), ("revisado", g["revisao"], arqs["codigo"]),
                                          ("automatico", partida and pasta / partida, None)):
                    if masc and masc.is_file():
                        z.write(masc, f"{nome}_{estado}.nii.gz")
                        if cod and (pasta / cod).is_file():
                            z.write(pasta / cod, f"{nome}_{estado}_codigo.json")
                        break
                ficha, arq = sugestao_guardada(pasta, est)
                if ficha:
                    z.write(arq, f"sugestao_do_codigo/{nome}_SUGESTAO_DO_CODIGO.nii.gz")
                    z.writestr(f"sugestao_do_codigo/{nome}_SUGESTAO_DO_CODIGO.json", json.dumps(ficha, ensure_ascii=False, indent=1))
            if not z.namelist():
                raise ValueError("Este caso ainda não tem estrutura gravada.")
        return saida.getvalue()

    def arquivo_miniatura(self, proj, caso):
        """A miniatura feita para o projeto, no corte do alvo dele, ou a que serve para todos."""
        pasta = pasta_derivada(self.dados, caso["acervo"], caso.get("original", caso["id"]))
        return next((a for a in (pasta / f"miniatura_{proj['id']}.png", pasta / "miniatura.png") if a.is_file()), None)

    def miniatura(self, pid, cid):
        proj = self.projeto(pid)
        caso = next((c for c in proj.get("casos", []) if c["id"] == cid), None)
        if caso is None:
            raise ValueError("Caso fora do projeto.")
        self.imagem_caso(proj, caso)
        arq = self.arquivo_miniatura(proj, caso)
        return arq.read_bytes() if arq else None

    def mascara_recebida(self, aberto, bruto):
        nz, ny, nx = (aberto["meta"]["forma"][2], aberto["meta"]["forma"][1], aberto["meta"]["forma"][0])
        arr = np.frombuffer(bruto, dtype=np.uint8)
        if arr.size != nx * ny * nz or arr.max(initial=0) > 1:
            raise ValueError("Máscara com tamanho ou valores inválidos.")
        return arr.reshape(nz, ny, nx).transpose(2, 1, 0)

    def salvar(self, pid, cid, bruto, status, extra, eid=None, caixa=None, vazia=False):
        with trava(self.dados, "revisao"):
            try:
                return self._salvar(pid, cid, bruto, status, extra, eid, caixa, vazia)
            except BaseException:
                with self.lock:
                    self.abertos.clear()
                raise

    def _salvar(self, pid, cid, bruto, status, extra, eid=None, caixa=None, vazia=False):
        """Grava o desenho da tela. Só o que toca o desenho impede: outra TC no lugar desta, ou a própria estrutura gravada em outra
        janela. Órgãos, guias e outros casos podem mudar enquanto o médico desenha."""
        aberto = self.com_a_partida_da_tela(self.abrir_caso(pid, cid, eid, caixa), extra.get("partida"))
        arqs, est, proj, pasta, meta = aberto["arqs"], aberto["est"], aberto["proj"], aberto["pasta"], aberto["meta"]
        for rel in arqs.values():
            dentro(pasta, rel)
        if status not in ("rascunho", "revisado", "duvida", "descartado"):
            raise ValueError("Status inválido.")
        if extra.get("sha256_tc") != aberto["sha256_tc"] or sha(aberto["imagem"]) != aberto["sha256_tc"]:
            raise Conflito("A imagem desta TC mudou. Reabra a estrutura antes de salvar.")
        atual = marca_da_gravacao(pasta, arqs)
        if extra.get("gravada") != atual:
            raise Conflito(f"«{est['nome']}» foi gravada em outra janela depois de aberta nesta.", gravada=atual)
        local, corpo = self.separar_corpo(aberto, bruto)
        cheio, g = self.inteira(aberto, local), gravado(pasta, est, arqs)
        revisada_vazia = status == "revisado" and not cheio.any()
        if revisada_vazia and not vazia:
            raise Conflito(f"«{est['nome']}» está vazia. Para gravar como revisada, confirme que ela não existe nesta TC.", vazia=True)
        antes = self.partes_da_versao(proj, pasta, aberto["acervo"], aberto["imagem"])
        vinculo = dict(sha256_tc=aberto["sha256_tc"], acervo=aberto["caso"]["acervo"], caixa=meta["caixa"])
        historico = dentro(pasta, Path("historico") / est["id"] / uuid.uuid4().hex)

        def copiar(origens):
            historico.mkdir(parents=True, exist_ok=True)
            for arq, nome in origens:
                if arq and arq.is_file():
                    shutil.copyfile(arq, historico / ("anterior_" + nome))
        if extra.get("por_cima") and g["vivo"]:
            copiar([(g["rascunho"], "rascunho.nii.gz"), (pasta / arqs["ficha_rascunho"], "ficha_rascunho.json"), (pasta / arqs["codigo_rascunho"], "codigo_rascunho.json")])
        if status == "rascunho":
            codigo = self.montar_codigo(aberto, cheio, corpo, status)
            principal, reserva = pasta / arqs["rascunho"], pasta / arqs["reserva"]
            if g["rascunho"] == reserva:
                trocar(reserva, principal)
            self.gravar_nifti(aberto, cheio, reserva)
            codigo["sha256_mascara"] = sha(reserva)
            gravar_json(pasta / arqs["codigo_rascunho"], codigo)
            gravar_json(pasta / arqs["ficha_rascunho"], dict(**vinculo, id=uuid.uuid4().hex, sha256=codigo["sha256_mascara"], substitui=sha_se_houver(principal), minutos_ativos=extra.get("minutos", 0),
                        observacoes=extra.get("observacoes", ""), partida=meta["partida"], **self.do_codigo(corpo)))
            tentar(trocar, reserva, principal)
            tentar(self.acordo_em_dia, aberto, cheio)
            self._depois_de_salvar(aberto, antes)
            vivo = principal if sha_se_houver(principal) == codigo["sha256_mascara"] else reserva
            return dict(ok=True, status="rascunho", gravada=marca_da_gravacao(pasta, arqs), **self.guardar_na_tc(aberto, vivo, "rascunho", int(cheio.sum())))
        ini = aberto["inicial"] if aberto["inicial"] is not None else np.zeros(aberto["forma"], bool)
        novo = cheio > 0
        a, b = int(ini.sum()), int(novo.sum())
        ml = float(np.prod(meta["espacamento"])) / 1000
        ficha = dict(**vinculo, caso=cid, projeto=pid, estrutura=dict(id=est["id"], nome=est["nome"], valor=est.get("valor", 1)),
                     status=status, revisor=self.cfg["revisor"],
                     fim=datetime.now().isoformat(timespec="seconds"), minutos_ativos=extra.get("minutos", 0),
                     observacoes=extra.get("observacoes", ""), editor=f"The Forge {VERSAO}",
                     partida=meta["partida"], autoria=dict(meta.get("autoria") or {}, revisao_medica=self.cfg["revisor"]),
                     guias=aberto["guias_proj"], sala_limpa=meta["sala_limpa"], **self.do_codigo(corpo),
                     **(dict(vazio_confirmado=True) if revisada_vazia else {}),
                     voxels=b, volume_ml=round(b * ml, 4), dsc_partida_final=round(2 * int((ini & novo).sum()) / (a + b), 4) if a + b else 1.0,
                     voxels_acrescentados=int((novo & ~ini).sum()), voxels_removidos=int((ini & ~novo).sum()))
        if meta["partida"].get("substituida"):
            ficha.update(dsc_partida_final=None, voxels_acrescentados=None, voxels_removidos=None)
        codigo = self.montar_codigo(aberto, cheio, corpo, status, self.estudar(aberto, novo) if status != "descartado" else None)
        destino = pasta / arqs["revisao"]
        nova = historico / destino.name
        copiar([(g["revisao"], destino.name), (pasta / arqs["ficha"], Path(arqs["ficha"]).name), (pasta / arqs["codigo"], Path(arqs["codigo"]).name)])
        self.gravar_nifti(aberto, cheio, nova)
        codigo["sha256_mascara"] = sha(nova)
        ficha.update(versao_revisao=historico.name, arquivo=destino.name, sha256=codigo["sha256_mascara"], codigo=Path(arqs["codigo"]).name, rascunho_encerrado=g["marca"],
                     substitui=sha_se_houver(destino))
        gravar_json(historico / "codigo.json", codigo)
        gravar_json(historico / "ficha.json", ficha)
        gravar_json(pasta / arqs["codigo"], codigo)
        gravar_json(pasta / arqs["ficha"], ficha)
        # GUARDA: daqui em diante a revisão já vale, e o que falhar abaixo não a desfaz: a máscara está no histórico. O rascunho
        # encerrado não conta enquanto a ficha dele estiver no disco, por isso ela é a última a sair.
        tentar(gravar_atomico, destino, lambda p: shutil.copyfile(nova, p))
        tentar(apagar, *(pasta / arqs[k] for k in ("reserva", "rascunho", "codigo_rascunho", "ficha_rascunho")))
        tentar(acrescentar_linha, proj["_pasta"] / "indice_revisao.jsonl", json.dumps(ficha, ensure_ascii=False))
        self._depois_de_salvar(aberto, antes)
        return dict(ok=True, status=status, gravada=marca_da_gravacao(pasta, arqs), voxels=b, volume_ml=ficha["volume_ml"],
                    partida=dict(tipo="revisao_anterior", arquivo=arqs["revisao"].replace("\\", "/"), sha256=ficha["sha256"]),
                    **self.guardar_na_tc(aberto, nova, status, b, revisada_vazia))

    def guardar_na_tc(self, aberto, arq, status, voxels, vazia=False):
        """Põe o desenho gravado na anatomia da TC, onde os outros projetos o encontram. Aqui ele já está salvo no projeto: se a cópia
        falhar, a tela avisa e nada se perde."""
        est, caso, meta, estado = aberto["est"], aberto["caso"], aberto["meta"], anatomia.DO_PROJETO.get(status)
        if not estado or not (voxels or vazia):
            return {}
        try:
            primeira = aberto["estruturas"][est["id"]]["primeira_partida"]
            anatomia.guardar(self.dados, caso["acervo"], caso.get("original", caso["id"]), arq, nome=est["nome"], estado=estado, projeto=meta["projeto"], nome_projeto=meta["nome_projeto"],
                             cor=est.get("cor", ""), revisor=self.cfg["revisor"], volume_ml=round(voxels * float(np.prod(meta["espacamento"])) / 1000, 2),
                             redes=anatomia.redes_de(aberto["pasta"], primeira.get("arquivo")), sha256_tc=aberto["sha256_tc"])
        except (OSError, ValueError, Conflito) as erro:
            return dict(anatomia=f"«{est['nome']}» foi salva neste projeto, mas não ficou guardada na TC para os outros: {erro}")
        if self.nuvem:
            self.nuvem.pedir(caso["acervo"], caso.get("original", caso["id"]))
        return {}

    def _depois_de_salvar(self, aberto, antes):
        """Relê só a estrutura gravada. Se outra coisa do caso mudou no meio, esquece o caso aberto e lê tudo de novo no próximo pedido."""
        proj, pasta, chave = self.projeto(aberto["meta"]["projeto"]), aberto["pasta"], (aberto["meta"]["projeto"], aberto["meta"]["caso"])
        depois = self.partes_da_versao(proj, pasta, aberto["acervo"], aberto["imagem"])
        mudou = {p for p in set(antes) | set(depois) if antes.get(p) != depois.get(p)}
        with self.lock:
            base = self.abertos.get(chave)
            if not base or base["versao"] != self.versao_de(antes) or not mudou <= {str(pasta / rel) for rel in aberto["arqs"].values()}:
                self.abertos.clear()
                return
        nova, versao = self._ler_estrutura(proj, aberto["caso"], pasta, aberto["est"], base["ler_mascara"], aberto["sha256_tc"]), self.versao_de(depois)
        # GUARDA: o caso aberto é trocado por um novo, sem alterar o antigo: outra resposta em andamento ainda pode usá-lo.
        natural = [[min(a, c), max(b, d)] for (a, b), (c, d) in zip(base["natural"], base["meta"]["caixa"])]
        base = dict(base, versao=versao, natural=natural, meta=dict(base["meta"], versao=versao), estruturas=dict(base["estruturas"], **{aberto["est"]["id"]: nova}))
        with self.lock:
            self.abertos = {chave: base}

    def interpolar(self, pid, cid, bruto, eid=None, caixa=None):
        """Preenche cortes axiais vazios entre dois cortes desenhados, por distância assinada."""
        aberto = self.abrir_caso(pid, cid, eid, caixa)
        m = self.mascara_recebida(aberto, bruto).astype(bool).copy()
        zs = [z for z in range(m.shape[2]) if m[:, :, z].any()]
        preenchidos = []
        for z1, z2 in zip(zs[:-1], zs[1:]):
            if z2 - z1 < 2 or z2 - z1 > 12:
                continue
            d1, d2 = distancia_assinada(m[:, :, z1]), distancia_assinada(m[:, :, z2])
            for z in range(z1 + 1, z2):
                t = (z - z1) / (z2 - z1)
                m[:, :, z] = ((1 - t) * d1 + t * d2) <= 0
                preenchidos.append(z)
        saida = np.ascontiguousarray(m.astype(np.uint8).transpose(2, 1, 0)).tobytes()
        return saida, preenchidos


def tentar(fazer, *a, **k):
    """Faz o que pode ficar para depois: se outro programa segura o arquivo, segue sem ele."""
    try:
        fazer(*a, **k)
    except OSError:
        pass


def apagar(*arquivos):
    """Um depois do outro, parando no primeiro que não sair."""
    for arq in arquivos:
        arq.unlink(missing_ok=True)


def acrescentar_linha(arq, texto):
    with open(arq, "a", encoding="utf-8") as f:
        f.write(texto + "\n")


def caixa_pedida(q):
    """A região de trabalho que a tela tem: x0,x1,y0,y1,z0,z1 em índices da TC inteira. None quando ela ainda não abriu o caso."""
    if not q.get("caixa"):
        return None
    v = [int(n) for n in q["caixa"][0].split(",")]
    if len(v) != 6:
        raise ValueError("Região de trabalho inválida.")
    return [v[0:2], v[2:4], v[4:6]]


def para_tela(arr):
    """Os bytes na ordem em que o editor lê: x varia primeiro, depois y, depois z."""
    return np.ascontiguousarray(arr.transpose(2, 1, 0)).tobytes()


def resumo_do_item(item, caso=None):
    """O que a lista de casos e o editor mostram da TC, tirado do índice do acervo, com a nota do próprio caso."""
    r = {k: item[k] for k in ("sexo", "idade", "exame", "espacamento_mm", "extensao_z_mm", "contraste", "patologia", "posicao", "nota") if item.get(k)} if item else {}
    nota = " ".join(n for n in (r.get("nota"), (caso or {}).get("nota")) if n)
    return dict(r, nota=nota) if nota else r


def para_ras_forma(forma, ornt):
    # GUARDA: apply_orientation transpõe pelos eixos em argsort(ornt[:, 0]); a forma segue a mesma ordem.
    return tuple(int(forma[int(i)]) for i in np.argsort(ornt[:, 0]))


def distancia_assinada(fatia):
    if not fatia.any():
        return np.full(fatia.shape, 1e6, np.float32)
    dentro = ndi.distance_transform_edt(fatia)
    fora = ndi.distance_transform_edt(~fatia)
    return (fora - dentro).astype(np.float32)




def _original():
    """O radai_original da suíte que traz esta pasta, ou None quando a Forge roda sozinha."""
    import importlib.util
    for pasta in (APP.parent, APP.parent.parent / "app"):
        fonte = pasta / "radai_original.py"
        if fonte.is_file():
            spec = importlib.util.spec_from_file_location("radai_original", fonte)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            return modulo
    return None


class Servidor(ThreadingHTTPServer):

    request_queue_size = 128
    # GUARDA: no Windows o SO_REUSEADDR, ligado por padrão no HTTPServer, deixa dois servidores na mesma porta e os pedidos se dividem.
    allow_reuse_address = os.name != "nt"


def criar_handler(forge):
    original = _original()
    neutra = original is not None and original.alterada()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def responder(self, codigo, tipo, corpo, cabecalhos=None):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (cabecalhos or {}).items():
                self.send_header(k, v)
            try:
                self.end_headers()
                self.wfile.write(corpo)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                self.close_connection = True

        def json(self, obj, codigo=200):
            self.responder(codigo, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def host_ok(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def corpo(self):
            texto = self.headers.get("Content-Length") or "0"
            invalido = not re.fullmatch("[0-9]{1,18}", texto) or self.headers.get("Transfer-Encoding")
            if invalido or int(texto) > CORPO_MAX:
                self.close_connection = True
                raise Recusa("Tamanho do pedido inválido.", 400) if invalido else Recusa(f"O pedido passa de {CORPO_MAX >> 20} MB.", 413)
            bruto = self.rfile.read(int(texto))
            if len(bruto) != int(texto):
                self.close_connection = True
                raise Recusa("O pedido chegou incompleto.", 400)
            return bruto

        def erro(self, e):
            codigo = e.codigo if isinstance(e, Recusa) else 409 if isinstance(e, Conflito) else 403 if isinstance(e, PermissionError) else 400
            self.json(dict(getattr(e, "dados", None) or {}, erro=str(e)), codigo)

        def do_GET(self):
            if not self.host_ok():
                return self.responder(403, "text/plain", b"host")
            url = urlparse(self.path)
            partes = [unquote(p) for p in url.path.strip("/").split("/") if p]
            try:
                if partes[:1] == ["api"]:
                    return self.api_get(partes[1:], parse_qs(url.query))
                return self.estatico(url.path)
            except Exception as e:  # noqa: BLE001 - qualquer falha vira resposta legível
                return self.erro(e)

        def do_POST(self):
            if not self.host_ok() or self.headers.get("X-Forge-Acao") != "1":
                self.close_connection = True
                return self.json(dict(erro="Pedido fora da interface local."), 403)
            url = urlparse(self.path)
            partes = [unquote(p) for p in url.path.strip("/").split("/") if p]
            try:
                return self.api_post(partes[1:], parse_qs(url.query), self.corpo())
            except Exception as e:  # noqa: BLE001
                return self.erro(e)

        def api_get(self, p, q):
            if p == ["estado"]:
                ls = achar_local_suite()
                return self.json(dict(versao=VERSAO, dados=str(forge.dados), local_suite=str(ls) if ls else None,
                                      revisor=forge.cfg["revisor"], acervos=forge.acervos()))
            if p == ["projetos"]:
                return self.json(forge.resumo_projetos())
            if len(p) == 3 and p[0] == "projeto" and p[2] == "lote":
                return self.json(forge.lote_estado(p[1]))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "exportacao":
                return self.json(forge.exportacao_estado(p[1]))
            if p == ["segmentacao", "catalogo"]:
                return self.json(forge.catalogo_segmentacao())
            if len(p) == 4 and p[0] == "projeto" and p[2] == "estudo":
                return self.json(forge.estudo_do_projeto(p[1], p[3]))
            if len(p) == 2 and p[0] == "projeto":
                proj = forge.projeto(p[1])
                lista = proj.get("casos", []) if proj.get("editavel") else []
                casos = [dict(c, item=resumo_do_item(item_do_indice(forge.dados, c["acervo"], c.get("original", c["id"])), c), **estado)
                         for c, estado in zip(lista, forge.estados_dos_casos(proj, lista))]
                return self.json(dict({k: v for k, v in proj.items() if not k.startswith("_")}, casos=casos,
                                      estruturas_lista=estruturas_do_projeto(proj) if proj.get("editavel") else []))
            if p == ["acervo", "versao"]:
                idx = indice(forge.dados)
                return self.json(dict(gerado_em=idx.get("gerado_em"), total=len(idx["imagens"])))
            if p == ["acervo", "indice"]:
                orgaos = ler_json(forge.dados / "derivados/orgaos.json", {})
                idx = indice(forge.dados)
                return self.json(dict(idx, imagens=[dict(i, guardadas_ml=anatomia.volumes(forge.dados, i["acervo"], i["id"], orgaos)) for i in idx["imagens"]]))
            if p == ["acervo", "fontes"]:
                return self.json(forge.fontes())
            if p == ["acervo", "download"]:
                return self.json(forge.download_estado())
            if p == ["banco"]:
                return self.json(forge.banco())
            if p == ["acervo", "importacao"]:
                return self.json(forge.importacao_estado())
            if p == ["modelos"]:
                import forge_modelos
                return self.json(forge_modelos.catalogo(achar_local_suite()))
            if p == ["docs", "gpu"]:
                return self.responder(200, "text/markdown; charset=utf-8", (DOCS / "GPU_NA_NUVEM.md").read_bytes())
            if len(p) == 4 and p[0] == "caso" and p[3] == "miniatura":
                png = forge.miniatura(p[1], p[2])
                return self.responder(200, "image/png", png) if png else self.responder(404, "text/plain", b"sem miniatura")
            if len(p) == 4 and p[0] == "caso" and p[3] == "pacote":
                nome = nome_de_arquivo(p[2])
                return self.responder(200, "application/zip", forge.pacote_do_caso(p[1], p[2]), {"Content-Disposition": f'attachment; filename="{nome}.zip"'})
            if len(p) == 4 and p[0] == "caso":
                falhas = forge.trazer_guardadas(p[1], [p[2]]) if p[3] == "meta" else []
                aberto = forge.abrir_caso(p[1], p[2], (q.get("estrutura") or [None])[0], caixa_pedida(q))
                if "versao" in q and q["versao"][0] != aberto["meta"]["versao"]:
                    raise Conflito("O caso mudou. Reabra a estrutura.")
                if p[3] == "meta":
                    return self.json(dict(aberto["meta"], aviso=f"O que esta TC já tinha guardado não pôde ser trazido: {falhas[0]}" if falhas else ""))
                if p[3] == "volume":
                    return self.responder(200, "application/octet-stream", aberto["vol"])
                if p[3] == "camadas":
                    return self.responder(200, "application/octet-stream", aberto["camadas"])
                if p[3] == "orgaos":
                    return self.responder(200, "application/octet-stream", para_tela(aberto["mapa"][aberto["corte"]]) if aberto["mapa"] is not None else b"")
                if p[3] == "guardada":
                    m = forge.camada_do_caso(aberto, (q.get("camada") or [""])[0])
                    if m is None:
                        raise ValueError("Esta estrutura não está mais guardada na TC. Reabra o caso.")
                    return self.responder(200, "application/octet-stream", para_tela(m.astype(np.uint8)))
                if p[3] == "sugestao":
                    return self.responder(200, "application/octet-stream", para_tela(forge.sugestao_do_caso(aberto, (q.get("sha256") or [None])[0]).astype(np.uint8)))
                if p[3] == "mascara":
                    m = aberto["carregada"]
                    return self.responder(200, "application/octet-stream", para_tela(m[aberto["corte"]].astype(np.uint8)) if m is not None else b"")
            raise ValueError("Rota desconhecida.")

        def api_post(self, p, q, corpo):
            if p[:1] == ["acervo"]:
                # GUARDA: estas rotas abrem processos; o cabeçalho próprio barra POST de outra origem (pedido
                # simples de formulário não leva cabeçalho personalizado sem preflight)
                if self.headers.get("X-Forge-Acao") != "1":
                    raise PermissionError("Pedido sem o cabeçalho da The Forge.")
                if p == ["acervo", "baixar"]:
                    return self.json(forge.baixar_iniciar(json.loads(corpo or b"{}")))
                if p == ["acervo", "bundle_offline"]:
                    return self.json(forge.bundle_offline(json.loads(corpo or b"{}")))
                if p == ["acervo", "instalar_offline"]:
                    return self.json(forge.instalar_offline(json.loads(corpo or b"{}")))
                if p == ["acervo", "importar"]:
                    return self.json(forge.importar_iniciar(json.loads(corpo or b"{}")))
                if p == ["acervo", "escolher_pasta"]:
                    return self.json(forge.escolher_pasta())
            if p == ["projetos"]:
                return self.json(forge.criar_projeto(json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "casos":
                return self.json(forge.adicionar_casos(p[1], json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "lote":
                return self.json(forge.lote_iniciar(p[1]))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "receita":
                return self.json(forge.aplicar_receita(p[1], json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "config":
                return self.json(forge.configurar(p[1], json.loads(corpo or b"{}")))
            if len(p) == 4 and p[0] == "projeto" and p[2:] == ["segmentacao", "itens"]:
                return self.json(forge.segmentacao_itens(p[1], json.loads(corpo or b"{}")))
            if len(p) == 4 and p[0] == "projeto" and p[2:] == ["segmentacao", "enviada"]:
                return self.json(forge.segmentacao_enviada(p[1], json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] in ("segmentar", "exportar"):
                if self.headers.get("X-Forge-Acao") != "1":
                    raise PermissionError("Pedido sem o cabeçalho da The Forge.")
                corpo_json = json.loads(corpo or b"{}")
                return self.json(forge.segmentar_local(p[1], corpo_json) if p[2] == "segmentar" else forge.exportar(p[1], corpo_json))
            if len(p) == 4 and p[0] == "caso" and p[3] == "salvar":
                extra = json.loads(unquote(self.headers.get("X-Forge-Ficha") or "%7B%7D"))
                return self.json(forge.salvar(p[1], p[2], corpo, q.get("status", ["rascunho"])[0], extra, (q.get("estrutura") or [None])[0], caixa_pedida(q),
                                              q.get("vazia") == ["1"]))
            if len(p) == 4 and p[0] == "caso" and p[3] == "dispensar":
                return self.json(forge.dispensar_sugestao(p[1], p[2], (q.get("estrutura") or [None])[0], (q.get("sha256") or [""])[0]))
            if len(p) == 4 and p[0] == "caso" and p[3] == "operar":
                return self.responder(200, "application/octet-stream", forge.operar(p[1], p[2], corpo, (q.get("estrutura") or [None])[0], caixa_pedida(q)))
            if len(p) == 4 and p[0] == "caso" and p[3] == "estudo":
                return self.json(forge.estudo_do_caso(p[1], p[2], corpo, (q.get("estrutura") or [None])[0], caixa_pedida(q)))
            if len(p) == 4 and p[0] == "caso" and p[3] == "interpolar":
                saida, cortes = forge.interpolar(p[1], p[2], corpo, (q.get("estrutura") or [None])[0], caixa_pedida(q))
                return self.responder(200, "application/octet-stream", saida,
                                      {"X-Forge-Cortes": json.dumps(cortes)})
            raise ValueError("Rota desconhecida.")

        def estatico(self, caminho):
            rel = caminho.strip("/") or "index.html"
            alvo = (WEB / rel).resolve()
            if not alvo.is_relative_to(WEB.resolve()) or not alvo.is_file():
                alvo = WEB / "index.html"
            tipo, corpo = TIPOS.get(alvo.suffix.lower(), "application/octet-stream"), alvo.read_bytes()
            if neutra:
                troca = original.substituto("/" + alvo.name)
                if troca:
                    return self.responder(*troca)
                corpo = original.neutralizar(tipo, corpo)
            self.responder(200, tipo, corpo)

    return Handler


def abrir_servidor(preferida, handler):
    """O servidor na porta preferida ou, se ela estiver ocupada, em qualquer uma livre. A porta já sai aberta, sem intervalo para outro tomá-la."""
    try:
        return Servidor(("127.0.0.1", preferida or 0), handler)
    except OSError:
        if not preferida:
            raise
        return Servidor(("127.0.0.1", 0), handler)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--porta", type=int)
    ap.add_argument("--abrir", action="store_true")
    ap.add_argument("--migrar-projeto", metavar="ID", help="migrar os casos com a fila e o editor fechados")
    a = ap.parse_args()
    cfg = carregar_config(a.config)
    forge = Forge(cfg)
    if a.migrar_projeto:
        print("Casos migrados:", forge.migrar_casos(a.migrar_projeto))
        return
    srv = abrir_servidor(a.porta if a.porta is not None else cfg["porta"], criar_handler(forge))
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    estado = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ForgeRT" / "forge-porta.txt"
    try:
        estado.parent.mkdir(parents=True, exist_ok=True)
        estado.write_text(url, encoding="utf-8")
    except OSError:
        pass
    print(f"The Forge {VERSAO} em {url}", flush=True)
    print(f"Dados: {cfg['dados']}", flush=True)
    print(f"Cópia dos desenhos: {cfg.get('nuvem') or 'desligada'}", flush=True)
    ls = achar_local_suite()
    print(f"Local Suite: {ls if ls else 'não encontrada'}", flush=True)
    if a.abrir:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
