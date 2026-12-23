"""The Forge: servidor local para montar coortes, desenhar estruturas e preparar o treino de modelos de contorno.

Serve a interface web e uma API em 127.0.0.1. Código e dados ficam separados: a raiz de dados vem de
configuração (arquivo, variável de ambiente ou argumento), nunca de caminho fixo no código.

Uso: python forge_servidor.py [--config caminho.json] [--porta N] [--abrir]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

VERSAO = "0.4.0"
APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from forge_integridade import (Conflito, atlas_ok, chave_caso, conferir_casos, dentro, licenca_publica,
                               pasta_local, trava, validar_id)

WEB = APP / "web"
DOCS = APP / "docs"
MARGEM_TRABALHO_MM = 25.0
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
         ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".ico": "image/x-icon", ".json": "application/json"}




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
                config=str(caminho))




def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def gravar_atomico(path, escrever, sufixo=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=sufixo or path.suffix)
    os.close(fd)
    try:
        escrever(Path(tmp))
        os.replace(tmp, path)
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


def indice(dados):
    """O índice do acervo, relido só quando o arquivo muda."""
    arq = Path(dados) / "acervo" / "indice.json"
    try:
        stat = arq.stat()
        mtime = (stat.st_mtime_ns, stat.st_ino, stat.st_size)
    except OSError:
        return {"imagens": [], "acervos": {}}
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
        return dict(revisao=arquivo_revisao(proj), rascunho="rascunho/mascara.nii.gz", ficha_rascunho="rascunho/ficha.json",
                    ficha="revisao/ficha.json")
    base = nome_de_arquivo(est["nome"])
    return dict(revisao=f"revisao/{base}_revisada.nii.gz", rascunho=f"rascunho/{est['id']}/mascara.nii.gz",
                ficha_rascunho=f"rascunho/{est['id']}/ficha.json", ficha=f"revisao/ficha_{est['id']}.json")




class Forge:
    def __init__(self, cfg):
        self.cfg = cfg
        self.dados = pasta_local(cfg["dados"])
        self.lock = threading.Lock()
        self.abertos = {}
        self.lote_proc = None
        self.baixar_proc = None
        self.importar_proc = None
        self.exportar_proc = None
        self.transporte = dict(rodando=False)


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
        """Rascunho de partida da estrutura no caso: o do lote (projeto antigo), o marcado no caso ou a segmentação automática."""
        if est.get("legado"):
            return caso.get("partida") if caso.get("partida") and (pasta / caso["partida"]).is_file() else None
        rel = (caso.get("partidas") or {}).get(est["id"])
        if rel and (pasta / rel).is_file():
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
        if ficha.get("sha256_tc") != (imagem_sha or sha(imagem)):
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

    def elegibilidade(self, proj, pasta, caso, est, imagem_sha=None):
        arqs = arquivos_da_estrutura(proj, est)
        if (pasta / arqs["rascunho"]).exists() or (pasta / arqs["ficha_rascunho"]).exists():
            return None, "em_edicao", {}
        editavel = est.get("origem", "desenho") == "desenho" or est.get("revisar")
        fonte = fonte_de_modelo(est)
        if fonte:
            self.conferir_licenca_derivado(dict(fonte), proj, est["nome"])
        ac, raiz, imagem = self.imagem_caso(proj, caso)
        if editavel:
            ficha = ler_json(dentro(pasta, arqs["ficha"]), {})
            arq = dentro(pasta, arqs["revisao"])
            if not ficha and not arq.exists():
                return None, "rascunho_ia" if self.partida_da_estrutura(proj, pasta, caso, est) else "vazio", {}
            est_ref = dict(id=est["id"], nome=est["nome"], valor=est.get("valor", 1))
            if (not arq.is_file() or ficha.get("estrutura") != est_ref or ficha.get("caso") != caso["id"]
                    or ficha.get("projeto") != proj["id"] or ficha.get("acervo") != ac["id"]
                    or not ficha.get("revisor") or ficha.get("sha256_tc") != (imagem_sha or sha(imagem))
                    or ficha.get("sha256") != sha(self.conferir_origem(proj, arq, raiz))):
                return None, "invalido", {}
            status = ficha.get("status")
            return (arq if status in ("revisado", "duvida") else None), status, ficha
        ficha = self.segmentacao_valida(proj, caso, fonte["tarefa"], [fonte["estrutura"]], imagem_sha)
        if not ficha:
            return None, "pendente", {}
        if fonte["estrutura"] in ficha.get("ausentes", []):
            return None, "ausente", ficha
        arq = dentro(pasta, arquivo_segmentacao(fonte["tarefa"], fonte["estrutura"]))
        return self.conferir_origem(proj, arq, raiz), "automatico", ficha

    def estado_estrutura(self, proj, pasta, caso, est):
        try:
            arq, estado, ficha = self.elegibilidade(proj, pasta, caso, est)
            return dict(estado=estado, revisor=ficha.get("revisor"), fim=ficha.get("fim"),
                        exportavel=bool(arq and estado in ("revisado", "automatico")))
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
        por = {e["id"]: self.estado_estrutura(proj, pasta, caso, e) for e in estruturas_do_projeto(proj)}
        estados = [v["estado"] for v in por.values()]
        pronto = bool(por) and all(v["exportavel"] for v in por.values())
        if pronto:
            estado = "automatico" if "automatico" in estados else "revisado"
        else:
            estado = next((s for s in ("invalido", "descartado", "duvida", "em_edicao", "pendente", "ausente",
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
        com_duvida = bool(por) and all(v["exportavel"] or v["estado"] == "duvida" for v in por.values())
        if com_duvida:
            try:
                self.conferir_exportacao(proj, caso)
            except (OSError, ValueError) as erro:
                bloqueio = str(erro)
        return dict(estado=estado, exportavel=pronto and not bloqueio, exportavel_com_duvida=com_duvida and not bloqueio,
                    bloqueio=bloqueio, revisor=fichas[-1]["revisor"] if fichas else None,
                    fim=fichas[-1]["fim"] if fichas else None, estruturas=por, segmentado=segmentado)

    def resumo_projetos(self):
        saida = []
        for p in self.registro()["projetos"]:
            try:
                if p.get("editavel"):
                    proj = self.projeto(p["id"])
                    estados = [self.estado_caso(proj, c)["estado"] for c in proj.get("casos", [])]
                    saida.append(dict(id=p["id"], nome=proj["nome"], versao=proj.get("versao"), editavel=True,
                                      estrutura=proj.get("estrutura"), licenca_alvo=proj.get("licenca_alvo"),
                                      sala_limpa=proj.get("sala_limpa", False), meta=proj.get("meta_casos"),
                                      casos=len(estados), revisados=estados.count("revisado"),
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
        return dict(id=pid)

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
            if self.exportar_proc is not None and self.exportar_proc.poll() is None:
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
        if self.exportar_proc is not None and self.exportar_proc.poll() is None:
            raise ValueError("Já há uma exportação rodando.")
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
        with open(proj["_pasta"] / "exportacao.log", "a", encoding="utf-8") as log:
            self.exportar_proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, cwd=str(APP),
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return dict(ok=True)

    def exportacao_estado(self, pid):
        proj = self.projeto(pid)
        rodando = self.exportar_proc is not None and self.exportar_proc.poll() is None
        return dict(rodando=rodando, progresso=ler_json(proj["_pasta"] / "exportacao.json"))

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
        return dict(adicionados=novos, total=len(info["casos"]))


    def lote_estado(self, pid):
        from forge_lote import etapas_do_projeto, nome_da_etapa, pendencias
        proj = self.projeto(pid)
        etapas = etapas_do_projeto(proj)
        fila = pendencias(proj, proj["_pasta"])
        casos_pendentes = len({c["id"] for c, _e in fila})
        rodando = self.lote_proc is not None and self.lote_proc.poll() is None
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
        if self.lote_proc is not None and self.lote_proc.poll() is None:
            raise ValueError("Já há um lote rodando.")
        ls = achar_local_suite()
        if ls is None:
            raise ValueError("Instale a Local Suite: o lote usa os modelos abertos dela.")
        python = ls / "python" / "python.exe"
        log = open(proj["_pasta"] / "lote_guias.log", "a", encoding="utf-8")
        extra = (["--segmentar"] if segmentar else []) + (["--casos", *casos] if casos else [])
        self.lote_proc = subprocess.Popen([str(python), "-B", str(APP / "forge_lote.py"), "--dados", str(self.dados), "--projeto", pid, *extra],
                                          stdout=log, stderr=subprocess.STDOUT, cwd=str(APP),
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return dict(ok=True, pid=self.lote_proc.pid)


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
                    transporte=self.transporte, download=self.download_estado(), importacao=self.importacao_estado(), indice_em=idx.get("gerado_em"))

    def importacao_estado(self):
        rodando = self.importar_proc is not None and self.importar_proc.poll() is None
        return dict(rodando=rodando, progresso=ler_json(self.dados / "acervo" / "importacao.json"))

    def importar_iniciar(self, corpo):
        if self.importar_proc is not None and self.importar_proc.poll() is None:
            raise ValueError("Já há uma importação rodando.")
        pasta = Path(str(corpo.get("pasta") or "")).expanduser()
        nome = str(corpo.get("nome") or "").strip()
        if not pasta.is_absolute() or not pasta.is_dir():
            raise ValueError("Informe o caminho completo de uma pasta que exista.")
        if not nome:
            raise ValueError("Dê um nome ao acervo importado.")
        dados = self.dados.resolve()
        if pasta.resolve().is_relative_to(dados):
            raise ValueError("A pasta já está dentro da raiz de dados da The Forge.")
        log = open(self.dados / "acervo" / "importacao.log", "a", encoding="utf-8")
        self.importar_proc = subprocess.Popen([sys.executable, "-B", str(APP / "forge_importar.py"), "--dados", str(self.dados),
                                               "--pasta", str(pasta), "--nome", nome, "--licenca", str(corpo.get("licenca") or "")],
                                              stdout=log, stderr=subprocess.STDOUT, cwd=str(APP),
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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
        rodando = self.baixar_proc is not None and self.baixar_proc.poll() is None
        return dict(rodando=rodando, progresso=ler_json(self.dados / "acervo" / "download.json"))

    def baixar_iniciar(self, corpo):
        if self.baixar_proc is not None and self.baixar_proc.poll() is None:
            raise ValueError("Já há um download rodando.")
        conhecidas = {f["id"]: f for f in ler_json(APP / "forge_fontes.json")["fontes"]}
        ids = [i for i in corpo.get("fontes", []) if i in conhecidas and conhecidas[i]["tipo"] in ("zenodo", "tcia", "http")]
        if not ids:
            raise ValueError("Escolha uma fonte de download automático.")
        log = open(self.dados / "acervo" / "download.log", "a", encoding="utf-8")
        self.baixar_proc = subprocess.Popen([sys.executable, "-B", str(APP / "forge_baixar.py"), "--dados", str(self.dados),
                                             "--fontes", *ids], stdout=log, stderr=subprocess.STDOUT, cwd=str(APP),
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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

    def _transporte(self, modo, pasta):
        def executar():
            try:
                r = subprocess.run([sys.executable, "-B", str(APP / "forge_offline.py"), modo, str(self.dados), str(pasta)],
                                   cwd=APP, capture_output=True, encoding="utf-8", errors="replace",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if r.returncode:
                    raise ValueError((r.stderr or r.stdout or "Falha no pacote.").strip().splitlines()[-1][:500])
                fim = r.stdout.strip().splitlines()[-1]
                self.transporte = dict(rodando=False, modo=modo, resultado=fim)
            except Exception as erro:
                self.transporte = dict(rodando=False, modo=modo, erro=str(erro))

        with self.lock:
            if self.transporte["rodando"] or self.download_estado()["rodando"] or self.importacao_estado()["rodando"]:
                raise ValueError("Aguarde a transferência de acervos em andamento.")
            self.transporte = dict(rodando=True, modo=modo)
            threading.Thread(target=executar, daemon=True).start()
        return dict(ok=True, destino=str(pasta))


    def conferir_origem(self, proj, caminho, acervo_caso):
        """Sala limpa por código: só lê dentro da pasta do caso no projeto ou da pasta do caso no acervo."""
        real = Path(caminho).resolve()
        for proibida in proj.get("fontes_proibidas", []):
            if real.is_relative_to((self.dados / proibida).resolve()):
                raise PermissionError(f"Fonte proibida pela sala limpa: {proibida}")
        if not (real.is_relative_to(proj["_pasta"]) or real.is_relative_to(acervo_caso.resolve())):
            raise PermissionError(f"Arquivo fora do projeto e do acervo: {real.name}")
        return real

    def versao_caso(self, proj, pasta, acervo, imagem):
        arquivos = {imagem, proj["_pasta"] / "projeto.json", self.dados / "acervo/acervos.json"}
        arquivos.update(p for p in pasta.rglob("*") if p.is_file() and "historico" not in p.relative_to(pasta).parts
                        and p.name.endswith((".nii.gz", ".nii", ".json")))
        for g in proj.get("guias", []):
            if g.get("origem", "caso") != "caso":
                arquivos.add(dentro(acervo, g["arquivo"]))
        if proj.get("regiao_trabalho"):
            arquivos.add(dentro(acervo, proj["regiao_trabalho"]))
        h = hashlib.sha256()
        for p in sorted(arquivos):
            if p.is_file():
                st = p.stat()
                h.update(str((p, st.st_size, st.st_mtime_ns, st.st_ino)).encode())
        return h.hexdigest()

    def abrir_caso(self, pid, cid, eid=None):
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
        chave = (pid, cid, est["id"])
        arqs = arquivos_da_estrutura(proj, est)
        ac, pasta_acervo, ct_path = self.imagem_caso(proj, caso)
        pasta = dentro(proj["_pasta"], Path("casos") / cid)
        versao = self.versao_caso(proj, pasta, pasta_acervo, ct_path)
        with self.lock:
            cache = self.abertos.get(chave)
            if cache and cache["meta"]["versao"] == versao:
                return cache
        ct = nib.load(str(ct_path))
        para_ras = nib.orientations.io_orientation(ct.affine)
        inversa = nib.orientations.ornt_transform(nib.orientations.axcodes2ornt(("R", "A", "S")), para_ras)
        aff_ras = ct.affine @ nib.orientations.inv_ornt_aff(para_ras, ct.shape)
        esp = nib.affines.voxel_sizes(aff_ras)

        def ras(arr):
            return nib.orientations.apply_orientation(np.asarray(arr), para_ras)

        def ler_mascara(caminho):
            real = self.conferir_origem(proj, caminho, pasta_acervo)
            img = nib.load(str(real))
            if img.shape != ct.shape or not np.allclose(img.affine, ct.affine, atol=1e-4, rtol=0):
                raise ValueError(f"{real.name} fora da grade da TC.")
            return ras(np.asarray(img.dataobj)), real

        guias, mapas = [], []
        bit = 1
        for g in proj.get("guias", []):
            caminho = (pasta / g["arquivo"]) if g.get("origem", "caso") == "caso" else (pasta_acervo / g["arquivo"])
            if not caminho.is_file():
                continue
            arr, real = ler_mascara(caminho)
            for valor, rot in g.get("rotulos", {"1": dict(nome=g["nome"], cor=g.get("cor", "#8fb3ff"))}).items():
                if bit > 15:
                    break
                mapas.append((bit, arr == int(valor) if g.get("rotulos") else arr > 0))
                guias.append(dict(bit=bit, id=f"{g['id']}:{valor}", nome=rot["nome"], cor=rot["cor"],
                                  fonte=g.get("fonte", g["id"]), visivel=rot.get("visivel", True)))
                bit += 1
            g["_sha256"] = sha(real)


        mostrados = set()
        for outra in estruturas_do_projeto(proj):
            if outra["id"] == est["id"] or bit > 15:
                continue
            oa = arquivos_da_estrutura(proj, outra)
            rel = next((r for r in (oa["rascunho"], oa["revisao"], self.partida_da_estrutura(proj, pasta, caso, outra))
                        if r and (pasta / r).is_file()), None)
            if not rel:
                continue
            arr, _real = ler_mascara(pasta / rel)
            mapas.append((bit, arr > 0))
            mostrados.add(rel)
            guias.append(dict(bit=bit, id=f"estrutura:{outra['id']}", nome=outra["nome"], cor=outra["cor"], visivel=True,
                              fonte="estrutura do projeto, " + {"revisao": "revisada", "rascunho": "em edição"}.get(rel.split("/")[0], "rascunho de IA")))
            bit += 1

        partida_rel = self.partida_da_estrutura(proj, pasta, caso, est)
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
                if rel not in mostrados and rel != partida_rel:
                    segs.append((arq, fs))
        for n, (arq, fs) in enumerate(segs):
            if bit > 15:
                break
            arr, _real = ler_mascara(arq)
            mapas.append((bit, arr > 0))
            base = arq.name[:-7]
            info_est = (fs.get("estruturas") or {}).get(base) or {}
            guias.append(dict(bit=bit, id=f"seg:{arq.parent.name}:{base}", nome=info_est.get("nome") or base, cor=CORES[n % len(CORES)],
                              fonte=f"{fs.get('motor') or arq.parent.name}, segmentação automática" + (" com acabamento" if fs.get("pos_por_estrutura", {}).get(info_est.get("nome"), fs.get("pos_processamento")) else ""),
                              visivel=len(segs) <= 6))
            bit += 1



        partida = dict(tipo="vazio")
        inicial = None
        for tipo, rel in (("revisao_anterior", arqs["revisao"]), ("rascunho_ia", partida_rel)):
            if rel and (pasta / rel).is_file():
                inicial, real = ler_mascara(pasta / rel)
                inicial = inicial > 0
                partida = dict(tipo=tipo, arquivo=str(real.relative_to(pasta)).replace("\\", "/"), sha256=sha(real))
                break
        carregada, em_curso = inicial, ler_json(pasta / arqs["ficha_rascunho"], {})
        if (pasta / arqs["rascunho"]).is_file():
            carregada, _ = ler_mascara(pasta / arqs["rascunho"])
            carregada = carregada > 0
        registro = em_curso or ler_json(pasta / arqs["ficha"], {})
        if registro.get("sha256_tc") and registro["sha256_tc"] != sha(ct_path):
            raise Conflito("A imagem mudou desde a gravação. Confira a origem antes de editar.")
        if registro.get("sha256"):
            arquivo = pasta / arqs["rascunho" if em_curso else "revisao"]
            if not arquivo.is_file() or sha(arquivo) != registro["sha256"]:
                raise Conflito("A máscara diverge da ficha. Recupere a versão conferida.")
        autoria = autoria_da_partida(pasta, partida_rel)
        if autoria is None and partida_rel and partida_rel.startswith("segmentacao/"):
            fs = ler_json(pasta / Path(partida_rel).parent / "ficha.json", {})
            autoria = dict(desenho=f"{fs.get('motor') or Path(partida_rel).parent.name}, segmentação automática"
                           + (" com acabamento da Local Suite" if fs.get("pos_processamento") else ""), revisao_medica="pendente")


        ref = None
        if proj.get("regiao_trabalho"):
            caminho, valores = referencia_caso(self.dados, ac, caso, proj["regiao_trabalho"])
            if caminho and caminho.is_file():
                ref, _ = ler_mascara(caminho)
                ref = np.isin(ref, valores) if valores else ref > 0
        forma = np.asarray(para_ras_forma(ct.shape, para_ras))
        if ref is not None and ref.any():
            m = np.ceil(MARGEM_TRABALHO_MM / esp).astype(int)
            caixa = []
            for d in range(3):
                ix = np.flatnonzero(ref.any(axis=tuple(i for i in range(3) if i != d)))
                caixa.append((max(int(ix[0]) - int(m[d]), 0), min(int(ix[-1]) + int(m[d]) + 1, int(forma[d]))))
        else:
            caixa = [(0, int(n)) for n in forma]
        if carregada is not None and carregada.any():
            for d, (a, b) in enumerate(caixa):
                ix = np.flatnonzero(carregada.any(axis=tuple(i for i in range(3) if i != d)))
                caixa[d] = (min(a, int(ix[0])), max(b, int(ix[-1]) + 1))
        corte = tuple(slice(a, b) for a, b in caixa)
        vol = ras(ct.dataobj)[corte]
        vol = np.clip(np.asarray(vol, dtype=np.float32), -32768, 32767).astype("<i2")
        camadas = np.zeros(vol.shape, dtype="<u2")
        if carregada is not None:
            camadas |= carregada[corte].astype("<u2")
        for b, mapa in mapas:
            camadas |= (mapa[corte].astype("<u2") << b)
        meta = dict(projeto=pid, caso=cid, versao=versao, acervo=ac["nome"], licenca_acervo=ac.get("licenca"),
                    forma=[int(s) for s in vol.shape], espacamento=[float(e) for e in esp],
                    caixa=[list(par) for par in caixa], forma_total=[int(s) for s in forma], guias=guias,
                    editavel=dict(nome=est["nome"], cor=est["cor"], id=est["id"]), estrutura=est["id"],
                    estruturas=[dict(id=e["id"], nome=e["nome"], cor=e["cor"], **self.estado_estrutura(proj, pasta, caso, e)) for e in editaveis],
                    partida=partida, autoria=autoria, sala_limpa=proj.get("sala_limpa", False),
                    rascunho_em_curso=bool(em_curso), minutos_anteriores=float(em_curso.get("minutos_ativos", 0)),
                    observacoes=em_curso.get("observacoes", ""),
                    revisao_anterior=ler_json(pasta / arqs["ficha"]),
                    janela=proj.get("janela_inicial", dict(largura=800, nivel=200)),
                    revisor=self.cfg["revisor"])
        aberto = dict(meta=meta, vol=np.ascontiguousarray(vol.transpose(2, 1, 0)).tobytes(),
                      camadas=np.ascontiguousarray(camadas.transpose(2, 1, 0)).tobytes(),
                      ct=ct, inversa=inversa, corte=corte, forma=tuple(int(s) for s in forma), pasta=pasta,
                      carregada=carregada, imagem=ct_path, acervo=pasta_acervo, sha256_tc=sha(ct_path),
                      inicial=inicial, proj=proj, est=est, arqs=arqs, guias_proj=[dict(id=g["id"], sha256=g.get("_sha256")) for g in proj.get("guias", []) if g.get("_sha256")])
        if self.versao_caso(proj, pasta, pasta_acervo, ct_path) != versao:
            raise Conflito("O caso mudou durante a abertura. Reabra a estrutura.")
        with self.lock:
            self.abertos = {chave: aberto}
        return aberto

    def mascara_recebida(self, aberto, bruto):
        nz, ny, nx = (aberto["meta"]["forma"][2], aberto["meta"]["forma"][1], aberto["meta"]["forma"][0])
        arr = np.frombuffer(bruto, dtype=np.uint8)
        if arr.size != nx * ny * nz or arr.max(initial=0) > 1:
            raise ValueError("Máscara com tamanho ou valores inválidos.")
        return arr.reshape(nz, ny, nx).transpose(2, 1, 0)

    def salvar(self, pid, cid, bruto, status, extra, eid=None):
        with trava(self.dados, "revisao"):
            try:
                return self._salvar(pid, cid, bruto, status, extra, eid)
            finally:
                with self.lock:
                    self.abertos.clear()

    def _salvar(self, pid, cid, bruto, status, extra, eid=None):
        aberto = self.abrir_caso(pid, cid, eid)
        arqs, est = aberto["arqs"], aberto["est"]
        for rel in arqs.values():
            dentro(aberto["pasta"], rel)
        if extra.get("caixa", aberto["meta"]["caixa"]) != aberto["meta"]["caixa"]:
            raise Conflito("A região de trabalho mudou. Reabra a estrutura.")
        if extra.get("versao") != aberto["meta"]["versao"] or sha(aberto["imagem"]) != aberto["sha256_tc"]:
            raise Conflito("O caso mudou em outra sessão. Reabra a estrutura antes de salvar.")
        local = self.mascara_recebida(aberto, bruto)
        cheio = (aberto["carregada"].astype(np.uint8, copy=True) if aberto["carregada"] is not None
                 else np.zeros(aberto["forma"], np.uint8))
        cheio[aberto["corte"]] = local
        nativo = nib.orientations.apply_orientation(cheio, aberto["inversa"])
        ct = aberto["ct"]
        pasta = aberto["pasta"]

        def gravar_mascara(path):
            img = nib.Nifti1Image(nativo.astype(np.uint8), ct.affine)
            img.set_data_dtype(np.uint8)
            gravar_atomico(path, lambda p: nib.save(img, str(p)), ".nii.gz")

        meta = aberto["meta"]
        def versao_atual():
            return self.versao_caso(aberto["proj"], pasta, aberto["acervo"], aberto["imagem"])

        vinculo = dict(sha256_tc=aberto["sha256_tc"], acervo=next(c["acervo"] for c in aberto["proj"]["casos"] if c["id"] == cid))
        if status == "rascunho":
            gravar_mascara(pasta / arqs["rascunho"])
            gravar_json(pasta / arqs["ficha_rascunho"], dict(**vinculo, sha256=sha(pasta / arqs["rascunho"]), minutos_ativos=extra.get("minutos", 0),
                        observacoes=extra.get("observacoes", ""), partida=meta["partida"]))
            return dict(ok=True, status="rascunho", versao=versao_atual())
        if status not in ("revisado", "duvida", "descartado"):
            raise ValueError("Status inválido.")
        ini = aberto["inicial"] if aberto["inicial"] is not None else np.zeros(aberto["forma"], bool)
        novo = cheio > 0
        a, b = int(ini.sum()), int(novo.sum())
        ml = float(np.prod(meta["espacamento"])) / 1000
        ficha = dict(**vinculo, caso=cid, projeto=pid, estrutura=dict(id=est["id"], nome=est["nome"], valor=est.get("valor", 1)),
                     status=status, revisor=self.cfg["revisor"],
                     fim=datetime.now().isoformat(timespec="seconds"), minutos_ativos=extra.get("minutos", 0),
                     observacoes=extra.get("observacoes", ""), editor=f"The Forge {VERSAO}",
                     partida=meta["partida"], autoria=dict(meta.get("autoria") or {}, revisao_medica=self.cfg["revisor"]),
                     guias=aberto["guias_proj"], sala_limpa=meta["sala_limpa"],
                     voxels=b, volume_ml=round(b * ml, 4), dsc_partida_final=round(2 * int((ini & novo).sum()) / (a + b), 4) if a + b else 1.0,
                     voxels_acrescentados=int((novo & ~ini).sum()), voxels_removidos=int((ini & ~novo).sum()))
        destino = pasta / arqs["revisao"]
        import shutil
        import uuid
        historico = dentro(pasta, Path("historico") / est["id"] / uuid.uuid4().hex)
        historico.mkdir(parents=True, exist_ok=False)
        for tipo in ("revisao", "ficha"):
            anterior = pasta / arqs[tipo]
            if anterior.is_file():
                shutil.copyfile(anterior, historico / ("anterior_" + anterior.name))
        gravar_mascara(historico / destino.name)
        gravar_atomico(destino, lambda p: shutil.copyfile(historico / destino.name, p))
        ficha["versao_revisao"] = historico.name
        ficha["arquivo"] = destino.name
        ficha["sha256"] = sha(destino)
        gravar_json(historico / "ficha.json", ficha)
        gravar_json(pasta / arqs["ficha"], ficha)
        for rel in (arqs["rascunho"], arqs["ficha_rascunho"]):
            (pasta / rel).unlink(missing_ok=True)
        with open(aberto["proj"]["_pasta"] / "indice_revisao.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(ficha, ensure_ascii=False) + "\n")
        with self.lock:
            self.abertos.pop((pid, cid, est["id"]), None)
        return dict(ok=True, status=status, versao=versao_atual(), voxels=b, volume_ml=ficha["volume_ml"])

    def interpolar(self, pid, cid, bruto, eid=None):
        """Preenche cortes axiais vazios entre dois cortes desenhados, por distância assinada."""
        aberto = self.abrir_caso(pid, cid, eid)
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
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(n) if n else b""

        def erro(self, e):
            codigo = 409 if isinstance(e, Conflito) else 403 if isinstance(e, PermissionError) else 400
            self.json(dict(erro=str(e)), codigo)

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
            if len(p) == 2 and p[0] == "projeto":
                proj = forge.projeto(p[1])
                casos = [dict(c, **forge.estado_caso(proj, c)) for c in proj.get("casos", [])] if proj.get("editavel") else []
                return self.json(dict({k: v for k, v in proj.items() if not k.startswith("_")}, casos=casos,
                                      estruturas_lista=estruturas_do_projeto(proj) if proj.get("editavel") else []))
            if p == ["acervo", "versao"]:
                idx = indice(forge.dados)
                return self.json(dict(gerado_em=idx.get("gerado_em"), total=len(idx["imagens"])))
            if p == ["acervo", "indice"]:
                caminho = forge.dados / "acervo" / "indice.json"
                corpo = caminho.read_bytes() if caminho.is_file() else b'{"imagens": []}'
                return self.responder(200, "application/json; charset=utf-8", corpo)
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
            if len(p) == 4 and p[0] == "caso":
                aberto = forge.abrir_caso(p[1], p[2], (q.get("estrutura") or [None])[0])
                if "versao" in q and q["versao"][0] != aberto["meta"]["versao"]:
                    raise Conflito("O caso mudou. Reabra a estrutura.")
                if p[3] == "meta":
                    return self.json(aberto["meta"])
                if p[3] == "volume":
                    return self.responder(200, "application/octet-stream", aberto["vol"])
                if p[3] == "camadas":
                    return self.responder(200, "application/octet-stream", aberto["camadas"])
            raise ValueError("Rota desconhecida.")

        def api_post(self, p, q, corpo):
            if p[:1] == ["acervo"]:
                # GUARDA: estas rotas abrem processos; o cabeçalho próprio barra POST de outra origem (pedido
                # simples de formulário não leva cabeçalho personalizado sem preflight)
                if self.headers.get("X-Forge-Acao") != "1":
                    raise PermissionError("Pedido sem o cabeçalho da The Forge.")
                if p[-1] in ("baixar", "importar") and forge.transporte["rodando"]:
                    raise ValueError("Aguarde o pacote offline.")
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
                return self.json(forge.salvar(p[1], p[2], corpo, q.get("status", ["rascunho"])[0], extra, (q.get("estrutura") or [None])[0]))
            if len(p) == 4 and p[0] == "caso" and p[3] == "interpolar":
                saida, cortes = forge.interpolar(p[1], p[2], corpo, (q.get("estrutura") or [None])[0])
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


def porta_livre(preferida):
    if preferida:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", preferida))
                return preferida
            except OSError:
                pass
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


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
    porta = porta_livre(a.porta if a.porta is not None else cfg["porta"])
    srv = ThreadingHTTPServer(("127.0.0.1", porta), criar_handler(forge))
    url = f"http://127.0.0.1:{porta}/"
    estado = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ForgeRT" / "forge-porta.txt"
    try:
        estado.parent.mkdir(parents=True, exist_ok=True)
        estado.write_text(url, encoding="utf-8")
    except OSError:
        pass
    print(f"The Forge {VERSAO} em {url}", flush=True)
    print(f"Dados: {cfg['dados']}", flush=True)
    ls = achar_local_suite()
    print(f"Local Suite: {ls if ls else 'não encontrada'}", flush=True)
    if a.abrir:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
