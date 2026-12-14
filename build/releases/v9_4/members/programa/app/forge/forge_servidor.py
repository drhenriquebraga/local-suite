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

VERSAO = "0.1.0"
APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
WEB = APP / "web"
DOCS = APP / "docs"
MARGEM_TRABALHO_MM = 25.0
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
         ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".ico": "image/x-icon", ".json": "application/json"}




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
    dados = cfg.get("dados_forge") or cfg.get("saida") or os.environ.get("FORGE_DADOS")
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




class Forge:
    def __init__(self, cfg):
        self.cfg = cfg
        self.dados = cfg["dados"]
        self.lock = threading.Lock()
        self.abertos = {}
        self.lote_proc = None
        self.baixar_proc = None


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
                    pasta = (self.dados / p["pasta"]).resolve()
                    info = ler_json(pasta / "projeto.json")
                    if info is None:
                        raise ValueError(f"projeto.json ausente em {p['pasta']}")
                    return dict(info, id=pid, editavel=True, _pasta=pasta)
                return dict(p, _pasta=None)
        raise ValueError(f"Projeto desconhecido: {pid}")

    def estado_caso(self, proj, caso):
        pasta = proj["_pasta"] / "casos" / caso["id"]
        ficha = ler_json(pasta / "revisao" / "ficha.json")
        if ficha:
            return dict(estado=ficha["status"], revisor=ficha.get("revisor"), fim=ficha.get("fim"))
        if (pasta / "rascunho" / "mascara.nii.gz").is_file():
            return dict(estado="em_edicao")
        if caso.get("partida") and (pasta / caso["partida"]).is_file():
            return dict(estado="rascunho_ia")
        return dict(estado="vazio")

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

    def criar_projeto(self, corpo):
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
        casos = [dict(id=c["id"], acervo=c["acervo"]) for c in corpo.get("casos", []) if not permitidos or c["acervo"] in permitidos]
        info = dict(id=pid, nome=nome, versao="0.1", estrutura=corpo.get("estrutura", "").strip() or nome,
                    descricao=corpo.get("descricao", "").strip(), licenca_alvo=corpo.get("licenca_alvo", "Apache-2.0"),
                    sala_limpa=bool(corpo.get("sala_limpa", True)), acervos_permitidos=permitidos,
                    camada_editavel=dict(nome=corpo.get("rotulo", "Estrutura"), cor=corpo.get("cor", "#ff3b3b")),
                    guias=[], fontes_proibidas=ler_json(self.dados / "forge_projetos.json", {}).get("fontes_proibidas_padrao", []),
                    meta_casos=int(corpo.get("meta_casos", 30)), casos=casos,
                    criado_em=datetime.now().isoformat(timespec="seconds"))
        if corpo.get("filtro_acervo"):
            info["filtro_acervo"] = dict(corpo["filtro_acervo"], casos_que_passaram=corpo.get("total_filtrado"),
                                         amostra=corpo.get("amostra"))
        if corpo.get("regiao_trabalho"):
            info["regiao_trabalho"] = corpo["regiao_trabalho"]
        etapas = self.etapas_pedidas(corpo, info)
        if etapas:
            info["lote"] = dict(etapas=etapas, margem_mm=30.0)
        gravar_json(self.dados / pasta / "projeto.json", info)
        reg["projetos"].append(dict(id=pid, pasta=str(pasta).replace("\\", "/"), editavel=True))
        gravar_json(self.dados / "forge_projetos.json", reg)
        return dict(id=pid)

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
            if aberta and not m["serve_aberto"]:
                raise ValueError(f"{m['nome']} não serve a {uso} de um modelo {info['licenca_alvo']}: {m['nota']}")
            # GUARDA: rascunho e pesos de partida fazem do modelo novo um derivado; CC BY-SA obriga o derivado a
            # sair CC BY-SA. Guia só orienta o desenho e não entra aqui.
            if uso != "guia" and m["classe"] == "compartilha_igual" and "by-sa" not in info["licenca_alvo"].lower():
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
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        permitidos = set(proj.get("acervos_permitidos", []))
        info = ler_json(proj["_pasta"] / "projeto.json")
        atuais = {c["id"] for c in info["casos"]}
        novos = 0
        for c in corpo.get("casos", []):
            if permitidos and c["acervo"] not in permitidos:
                raise ValueError(f"O acervo {c['acervo']} não está entre os permitidos do projeto.")
            if c["id"] not in atuais:
                info["casos"].append(dict(id=c["id"], acervo=c["acervo"]))
                atuais.add(c["id"])
                novos += 1
        gravar_json(proj["_pasta"] / "projeto.json", info)
        return dict(adicionados=novos, total=len(info["casos"]))


    def lote_estado(self, pid):
        from forge_lote import etapas_do_projeto, nome_da_etapa, pendencias
        proj = self.projeto(pid)
        etapas = etapas_do_projeto(proj)
        fila = pendencias(proj, proj["_pasta"])
        casos_pendentes = len({c["id"] for c, _e in fila})
        rodando = self.lote_proc is not None and self.lote_proc.poll() is None
        return dict(motor=", ".join(nome_da_etapa(e) for e in etapas), etapas=[nome_da_etapa(e) for e in etapas],
                    licenca="licença de cada modelo na ficha da guia", pendentes=casos_pendentes, tarefas=len(fila),
                    rodando=rodando, local_suite=bool(achar_local_suite()), progresso=ler_json(proj["_pasta"] / "lote_guias.json"))

    def lote_iniciar(self, pid):
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        if self.lote_proc is not None and self.lote_proc.poll() is None:
            raise ValueError("Já há um lote rodando.")
        ls = achar_local_suite()
        if ls is None:
            raise ValueError("Instale a Local Suite: o lote usa os modelos abertos dela.")
        python = ls / "python" / "python.exe"
        log = open(proj["_pasta"] / "lote_guias.log", "a", encoding="utf-8")
        self.lote_proc = subprocess.Popen([str(python), "-B", str(APP / "forge_lote.py"), "--dados", str(self.dados), "--projeto", pid],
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

    def download_estado(self):
        rodando = self.baixar_proc is not None and self.baixar_proc.poll() is None
        return dict(rodando=rodando, progresso=ler_json(self.dados / "acervo" / "download.json"))

    def baixar_iniciar(self, corpo):
        if self.baixar_proc is not None and self.baixar_proc.poll() is None:
            raise ValueError("Já há um download rodando.")
        conhecidas = {f["id"]: f for f in ler_json(APP / "forge_fontes.json")["fontes"]}
        ids = [i for i in corpo.get("fontes", []) if i in conhecidas and conhecidas[i]["tipo"] == "zenodo"]
        if not ids:
            raise ValueError("Escolha uma fonte de download automático.")
        log = open(self.dados / "acervo" / "download.log", "a", encoding="utf-8")
        self.baixar_proc = subprocess.Popen([sys.executable, "-B", str(APP / "forge_baixar.py"), "--dados", str(self.dados),
                                             "--fontes", *ids], stdout=log, stderr=subprocess.STDOUT, cwd=str(APP),
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return dict(ok=True, fontes=ids)

    def bundle_offline(self, corpo):
        """Abre, numa janela visível, o Forge-Offline.ps1 que monta o bundle para levar a uma estação sem internet."""
        destino = Path(str(corpo.get("destino") or self.dados / "bundle_offline")).expanduser()
        if not destino.is_absolute():
            raise ValueError("Informe o caminho completo do destino, de preferência um disco externo.")
        if not any(Path(a["raiz"]).is_dir() for a in self.acervos()):
            raise ValueError("Nenhum acervo baixado nesta estação para levar.")
        destino.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(APP / "Forge-Offline.ps1"),
                          "-Montar", "-Dados", str(self.dados), "-Destino", str(destino), "-Pausar"],
                         cwd=str(APP), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        return dict(ok=True, destino=str(destino))


    def conferir_origem(self, proj, caminho, acervo_caso):
        """Sala limpa por código: só lê dentro da pasta do caso no projeto ou da pasta do caso no acervo."""
        real = Path(caminho).resolve()
        for proibida in proj.get("fontes_proibidas", []):
            if real.is_relative_to((self.dados / proibida).resolve()):
                raise PermissionError(f"Fonte proibida pela sala limpa: {proibida}")
        if not (real.is_relative_to(proj["_pasta"]) or real.is_relative_to(acervo_caso.resolve())):
            raise PermissionError(f"Arquivo fora do projeto e do acervo: {real.name}")
        return real

    def abrir_caso(self, pid, cid):
        chave = (pid, cid)
        with self.lock:
            if chave in self.abertos:
                return self.abertos[chave]
        proj = self.projeto(pid)
        if not proj.get("editavel"):
            raise ValueError("Projeto somente leitura.")
        caso = next((c for c in proj.get("casos", []) if c["id"] == cid), None)
        if caso is None:
            raise ValueError("Caso fora do projeto.")
        ac = self.acervo(caso["acervo"])
        pasta_acervo = Path(ac["raiz"]) / ac.get("pasta_caso", "{id}").format(id=cid)
        pasta = proj["_pasta"] / "casos" / cid
        ct_path = self.conferir_origem(proj, Path(ac["raiz"]) / ac["tc"].format(id=cid), pasta_acervo)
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
            if img.shape[:3] != ct.shape[:3] or not np.allclose(img.affine, ct.affine, atol=1e-4):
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



        partida = dict(tipo="vazio")
        inicial = None
        for tipo, rel in (("revisao_anterior", arquivo_revisao(proj)), ("rascunho_ia", caso.get("partida"))):
            if rel and (pasta / rel).is_file():
                inicial, real = ler_mascara(pasta / rel)
                inicial = inicial > 0
                partida = dict(tipo=tipo, arquivo=str(real.relative_to(pasta)).replace("\\", "/"), sha256=sha(real))
                break
        carregada, em_curso = inicial, ler_json(pasta / "rascunho" / "ficha.json", {})
        if (pasta / "rascunho" / "mascara.nii.gz").is_file():
            carregada, _ = ler_mascara(pasta / "rascunho" / "mascara.nii.gz")
            carregada = carregada > 0
        autoria = autoria_da_partida(pasta, caso.get("partida"))


        ref = None
        if proj.get("regiao_trabalho") and (pasta_acervo / proj["regiao_trabalho"]).is_file():
            ref, _ = ler_mascara(pasta_acervo / proj["regiao_trabalho"])
            ref = ref > 0
        forma = np.asarray(para_ras_forma(ct.shape, para_ras))
        if ref is not None and ref.any():
            m = np.ceil(MARGEM_TRABALHO_MM / esp).astype(int)
            caixa = []
            for d in range(3):
                ix = np.flatnonzero(ref.any(axis=tuple(i for i in range(3) if i != d)))
                caixa.append((max(int(ix[0]) - int(m[d]), 0), min(int(ix[-1]) + int(m[d]) + 1, int(forma[d]))))
        else:
            caixa = [(0, int(n)) for n in forma]
        corte = tuple(slice(a, b) for a, b in caixa)
        vol = ras(ct.dataobj)[corte]
        vol = np.clip(np.asarray(vol, dtype=np.float32), -32768, 32767).astype("<i2")
        camadas = np.zeros(vol.shape, dtype="<u2")
        if carregada is not None:
            camadas |= carregada[corte].astype("<u2")
        for b, mapa in mapas:
            camadas |= (mapa[corte].astype("<u2") << b)
        meta = dict(projeto=pid, caso=cid, acervo=ac["nome"], licenca_acervo=ac.get("licenca"),
                    forma=[int(s) for s in vol.shape], espacamento=[float(e) for e in esp],
                    caixa=caixa, forma_total=[int(s) for s in forma], guias=guias,
                    editavel=proj.get("camada_editavel", dict(nome="Estrutura", cor="#ff3b3b")),
                    partida=partida, autoria=autoria, sala_limpa=proj.get("sala_limpa", False),
                    rascunho_em_curso=bool(em_curso), minutos_anteriores=float(em_curso.get("minutos_ativos", 0)),
                    observacoes=em_curso.get("observacoes", ""),
                    revisao_anterior=ler_json(pasta / "revisao" / "ficha.json"),
                    janela=proj.get("janela_inicial", dict(largura=800, nivel=200)),
                    revisor=self.cfg["revisor"])
        aberto = dict(meta=meta, vol=np.ascontiguousarray(vol.transpose(2, 1, 0)).tobytes(),
                      camadas=np.ascontiguousarray(camadas.transpose(2, 1, 0)).tobytes(),
                      ct=ct, inversa=inversa, corte=corte, forma=tuple(int(s) for s in forma), pasta=pasta,
                      inicial=inicial, proj=proj, guias_proj=[dict(id=g["id"], sha256=g.get("_sha256")) for g in proj.get("guias", []) if g.get("_sha256")])
        with self.lock:
            self.abertos = {chave: aberto}
        return aberto

    def mascara_recebida(self, aberto, bruto):
        nz, ny, nx = (aberto["meta"]["forma"][2], aberto["meta"]["forma"][1], aberto["meta"]["forma"][0])
        arr = np.frombuffer(bruto, dtype=np.uint8)
        if arr.size != nx * ny * nz or arr.max(initial=0) > 1:
            raise ValueError("Máscara com tamanho ou valores inválidos.")
        return arr.reshape(nz, ny, nx).transpose(2, 1, 0)

    def salvar(self, pid, cid, bruto, status, extra):
        aberto = self.abrir_caso(pid, cid)
        local = self.mascara_recebida(aberto, bruto)
        cheio = np.zeros(aberto["forma"], np.uint8)
        cheio[aberto["corte"]] = local
        nativo = nib.orientations.apply_orientation(cheio, aberto["inversa"])
        ct = aberto["ct"]
        pasta = aberto["pasta"]

        def gravar_mascara(path):
            img = nib.Nifti1Image(nativo.astype(np.uint8), ct.affine)
            img.set_data_dtype(np.uint8)
            gravar_atomico(path, lambda p: nib.save(img, str(p)), ".nii.gz")

        meta = aberto["meta"]
        if status == "rascunho":
            gravar_mascara(pasta / "rascunho" / "mascara.nii.gz")
            gravar_json(pasta / "rascunho" / "ficha.json", dict(minutos_ativos=extra.get("minutos", 0),
                        observacoes=extra.get("observacoes", ""), partida=meta["partida"]))
            return dict(ok=True, status="rascunho")
        if status not in ("revisado", "duvida", "descartado"):
            raise ValueError("Status inválido.")
        ini = aberto["inicial"] if aberto["inicial"] is not None else np.zeros(aberto["forma"], bool)
        novo = cheio > 0
        a, b = int(ini.sum()), int(novo.sum())
        ml = float(np.prod(meta["espacamento"])) / 1000
        ficha = dict(caso=cid, projeto=pid, status=status, revisor=self.cfg["revisor"],
                     fim=datetime.now().isoformat(timespec="seconds"), minutos_ativos=extra.get("minutos", 0),
                     observacoes=extra.get("observacoes", ""), editor=f"The Forge {VERSAO}",
                     partida=meta["partida"], autoria=dict(meta.get("autoria") or {}, revisao_medica=self.cfg["revisor"]),
                     guias=aberto["guias_proj"], sala_limpa=meta["sala_limpa"],
                     voxels=b, volume_ml=round(b * ml, 4), dsc_partida_final=round(2 * int((ini & novo).sum()) / (a + b), 4) if a + b else 1.0,
                     voxels_acrescentados=int((novo & ~ini).sum()), voxels_removidos=int((ini & ~novo).sum()))
        destino = pasta / arquivo_revisao(aberto["proj"])
        gravar_mascara(destino)
        ficha["arquivo"] = destino.name
        ficha["sha256"] = sha(destino)
        gravar_json(pasta / "revisao" / "ficha.json", ficha)
        for nome in ("mascara.nii.gz", "ficha.json"):
            (pasta / "rascunho" / nome).unlink(missing_ok=True)
        with open(aberto["proj"]["_pasta"] / "indice_revisao.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(ficha, ensure_ascii=False) + "\n")
        with self.lock:
            self.abertos.pop((pid, cid), None)
        return dict(ok=True, status=status, voxels=b, volume_ml=ficha["volume_ml"])

    def interpolar(self, pid, cid, bruto):
        """Preenche cortes axiais vazios entre dois cortes desenhados, por distância assinada."""
        aberto = self.abrir_caso(pid, cid)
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




def criar_handler(forge):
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
            self.end_headers()
            self.wfile.write(corpo)

        def json(self, obj, codigo=200):
            self.responder(codigo, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def host_ok(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def corpo(self):
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(n) if n else b""

        def erro(self, e):
            codigo = 403 if isinstance(e, PermissionError) else 400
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
            if not self.host_ok():
                return self.responder(403, "text/plain", b"host")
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
            if len(p) == 2 and p[0] == "projeto":
                proj = forge.projeto(p[1])
                casos = [dict(c, **forge.estado_caso(proj, c)) for c in proj.get("casos", [])] if proj.get("editavel") else []
                return self.json(dict({k: v for k, v in proj.items() if not k.startswith("_")}, casos=casos))
            if p == ["acervo", "indice"]:
                caminho = forge.dados / "acervo" / "indice.json"
                corpo = caminho.read_bytes() if caminho.is_file() else b'{"imagens": []}'
                return self.responder(200, "application/json; charset=utf-8", corpo)
            if p == ["acervo", "fontes"]:
                return self.json(forge.fontes())
            if p == ["acervo", "download"]:
                return self.json(forge.download_estado())
            if p == ["modelos"]:
                import forge_modelos
                return self.json(forge_modelos.catalogo(achar_local_suite()))
            if p == ["docs", "gpu"]:
                return self.responder(200, "text/markdown; charset=utf-8", (DOCS / "GPU_NA_NUVEM.md").read_bytes())
            if len(p) == 4 and p[0] == "caso":
                aberto = forge.abrir_caso(p[1], p[2])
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
                if p == ["acervo", "baixar"]:
                    return self.json(forge.baixar_iniciar(json.loads(corpo or b"{}")))
                if p == ["acervo", "bundle_offline"]:
                    return self.json(forge.bundle_offline(json.loads(corpo or b"{}")))
            if p == ["projetos"]:
                return self.json(forge.criar_projeto(json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "casos":
                return self.json(forge.adicionar_casos(p[1], json.loads(corpo or b"{}")))
            if len(p) == 3 and p[0] == "projeto" and p[2] == "lote":
                return self.json(forge.lote_iniciar(p[1]))
            if len(p) == 4 and p[0] == "caso" and p[3] == "salvar":
                extra = json.loads(unquote(self.headers.get("X-Forge-Ficha") or "%7B%7D"))
                return self.json(forge.salvar(p[1], p[2], corpo, q.get("status", ["rascunho"])[0], extra))
            if len(p) == 4 and p[0] == "caso" and p[3] == "interpolar":
                saida, cortes = forge.interpolar(p[1], p[2], corpo)
                return self.responder(200, "application/octet-stream", saida,
                                      {"X-Forge-Cortes": json.dumps(cortes)})
            raise ValueError("Rota desconhecida.")

        def estatico(self, caminho):
            rel = caminho.strip("/") or "index.html"
            alvo = (WEB / rel).resolve()
            if not alvo.is_relative_to(WEB.resolve()) or not alvo.is_file():
                alvo = WEB / "index.html"
            self.responder(200, TIPOS.get(alvo.suffix.lower(), "application/octet-stream"), alvo.read_bytes())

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
    a = ap.parse_args()
    cfg = carregar_config(a.config)
    forge = Forge(cfg)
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
