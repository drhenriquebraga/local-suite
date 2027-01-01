"""Monta, a partir de um projeto da THE FORGE, o conjunto de treino no formato do nnU-Net v2.

Entram os casos em que toda estrutura desenhada está revisada e toda estrutura vinda de outro modelo tem a máscara
da segmentação automática. Cada estrutura vira um valor no rótulo, com o nome que ela tem no modelo novo; onde duas
se sobrepõem, a exportação requer uma escolha explícita, registrada sem alterar nenhuma máscara original.
Estrutura declarada dentro de outra (dentro_de) ou que pode cobrir outra (sobrepoe) vira região do nnU-Net: nenhum
voxel desenhado se perde e o modelo aprende cada uma inteira. Com cada_lado_e_um_caso, cada lado do corpo com todas
as estruturas desenhadas vira um caso, recortado no plano mediano e sempre virado para o mesmo lado.

Saída em <dados>/exportacao/<data>/Dataset<NNN>_Forge/: imagesTr, labelsTr, dataset.json, splits_final.json (cinco
divisões; a mesma imagem nunca aparece dos dois lados, mas duas imagens da mesma pessoa podem), procedencia.json e
LICENCAS.md, com a licença de cada imagem, de cada peso que gerou rótulo ou rascunho e do código que entrou no caminho.
O progresso vai para exportacao.json, na pasta do projeto.

Uso: python forge_exportar.py --dados <raiz> --projeto <id> [--dataset N] [--incluir-duvida]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import getpass
import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

import forge_modelos
import tempfile
import zlib
from forge_integridade import copia_tecnica, dentro, grupo_imagem, licenca_publica, trava
from forge_servidor import (indice, Forge, achar_local_suite, arquivos_da_estrutura, caminho_imagem, estruturas_do_projeto,
                            fonte_de_modelo, gravar_json, item_do_indice, ler_json, nome_de_arquivo, pasta_derivada, relacoes)

AVISO = "Toda saída de IA é rascunho sujeito a revisão médica. O modelo treinado com este conjunto não é dispositivo médico."
ACABAMENTO = dict(nome="Acabamento da Local Suite (suavizações e pós-processamento)", licenca="Apache-2.0 (código, sem pesos)",
                  autoria="Dr. Henrique Braga, Local Suite", fonte="Dr. Henrique Braga")
PRV_DA = dict(nome="PRV da descendente anterior (traçado algorítmico pelo sulco interventricular)", licenca="Apache-2.0 (código, sem pesos treinados)",
              autoria="Dr. Henrique Braga, Local Suite", fonte="Dr. Henrique Braga")
FORGE = dict(nome="THE FORGE (montagem da coorte, desenho e exportação)", licenca="Apache-2.0", autoria="Dr. Henrique Braga",
             fonte="Dr. Henrique Braga")
NNUNET = dict(nome="nnU-Net v2 (treino)", licenca="Apache-2.0", autoria="Isensee F. et al., DKFZ", fonte="https://github.com/MIC-DKFZ/nnUNet")


ROTULO_MAX = 255


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


class Regioes:
    """Os valores do rótulo. Cada estrutura tem o seu; a sobreposição declarada que não é de uma dentro da outra ganha um valor a mais."""

    def __init__(self, estruturas):
        self.nomes = {int(e["valor"]): e["nome"] for e in estruturas}
        if len(self.nomes) != len(estruturas) or not all(1 <= v <= ROTULO_MAX for v in self.nomes):
            raise ValueError(f"Cada estrutura precisa de um valor próprio, de 1 a {ROTULO_MAX}.")
        self.ancestrais, self.pares = relacoes(estruturas)
        self.extras = {}

    def podem(self, a, b):
        return frozenset((a, b)) in self.pares

    def valor(self, combinacao):
        dentro_de_outra = set().union(*(self.ancestrais[v] for v in combinacao))
        pontas = frozenset(combinacao) - dentro_de_outra
        if len(pontas) == 1:
            return next(iter(pontas))
        combinacao = frozenset(combinacao)
        if combinacao not in self.extras:
            novo = max(self.nomes) + len(self.extras) + 1
            if novo > ROTULO_MAX:
                raise ValueError(f"As estruturas e as sobreposições declaradas passam de {ROTULO_MAX} valores, o máximo do rótulo de treino. "
                                 "Divida o projeto ou retire uma sobreposição.")
            self.extras[combinacao] = novo
        return self.extras[combinacao]

    def tabela(self, combinacoes, volumes):
        """O valor de cada combinação no rótulo. A que ficou sem voxel não gasta valor."""
        return np.array([self.valor(k) if k and n else 0 for k, n in zip(combinacoes, volumes)], np.uint8)

    def dataset(self):
        """labels e regions_class_order do dataset.json. A de fora vem antes da de dentro, como o nnU-Net pede."""
        ordem = sorted(self.nomes, key=lambda v: (len(self.ancestrais[v]), v))
        if not self.pares:
            return dict(labels={"background": 0, **{self.nomes[v]: v for v in sorted(self.nomes)}})
        rotulos = {"background": 0}
        for v in ordem:
            valores = sorted([v] + [w for w, a in self.ancestrais.items() if v in a] + [x for c, x in self.extras.items() if v in c])
            rotulos[self.nomes[v]] = valores if len(valores) > 1 else valores[0]
        for c, x in sorted(self.extras.items(), key=lambda t: t[1]):
            nome = " + ".join(self.nomes[v] for v in sorted(c) if not any(v in self.ancestrais[w] for w in c))
            while nome in rotulos:
                nome += " (sobreposição)"
            rotulos[nome] = x
        return dict(labels=rotulos, regions_class_order=ordem + sorted(self.extras.values()))


def eixo_lateral(affine):
    """(eixo da matriz que vai de um lado ao outro do corpo, True se ele cresce para a direita da pessoa)."""
    codigos = nib.aff2axcodes(affine)
    eixo = next((i for i, c in enumerate(codigos) if c in ("L", "R")), None)
    if eixo is None:
        raise ValueError("Orientação da imagem sem eixo lateral.")
    return eixo, codigos[eixo] == "R"


def coluna_mediana(rotulos, chaves, eixo):
    """O plano mediano pelos ossos: o meio de cada par esquerdo e direito e o centro dos ossos ímpares."""
    centro = {}
    for valor, chave in chaves.items():
        n = np.flatnonzero((rotulos == int(valor)).any(tuple(i for i in range(3) if i != eixo)))
        if len(n):
            centro[chave] = float(np.average(np.arange(rotulos.shape[eixo]), weights=(rotulos == int(valor)).sum(tuple(i for i in range(3) if i != eixo))))
    meios = [(centro[c] + centro[c[:-5] + "_right"]) / 2 for c in centro if c.endswith("_left") and c[:-5] + "_right" in centro]
    meios += [v for c, v in centro.items() if not c.endswith(("_left", "_right"))]
    if not meios:
        raise ValueError("Sem os ossos que dão o plano mediano no mapa de órgãos.")
    return int(round(float(np.median(meios)) + 0.5))


def gravar_recorte(dados, affine, unidades, eixo, faixa, espelhar, meio, destino):
    """Grava a faixa de colunas; o lado esquerdo sai espelhado no plano mediano, no lugar em que o direito estaria.

    GUARDA: o nnU-Net lê a matriz e ignora a direção do cabeçalho, então o espelho precisa estar nos voxels.
    """
    corte = [slice(None)] * 3
    corte[eixo] = slice(*faixa)
    pedaco = np.asarray(dados)[tuple(corte)]
    origem = [0, 0, 0, 1]
    origem[eixo] = 2 * meio - faixa[1] if espelhar else faixa[0]
    if espelhar:
        pedaco = np.flip(pedaco, eixo)
    nova = np.array(affine, float)
    nova[:, 3] = affine @ origem
    img = nib.Nifti1Image(np.ascontiguousarray(pedaco), nova, dtype=pedaco.dtype)
    img.header.set_xyzt_units(*unidades)
    destino.parent.mkdir(parents=True, exist_ok=True)
    nib.save(img, str(destino))
    salvo = nib.load(str(destino))
    if salvo.shape != pedaco.shape or not np.array_equal(np.asarray(salvo.dataobj), pedaco):
        raise ValueError("Falha na verificação do recorte.")


def na_orientacao_padrao(img, rotulo):
    """Imagem e rótulo com os eixos em RAS. GUARDA: o nnU-Net não reorienta; coorte com orientações misturadas ensina o corpo virado."""
    padrao = nib.as_closest_canonical(img)
    troca = nib.orientations.ornt_transform(nib.orientations.io_orientation(img.affine), nib.orientations.axcodes2ornt(("R", "A", "S")))
    return padrao, np.ascontiguousarray(nib.orientations.apply_orientation(rotulo, troca))


def divisoes(casos, quantas=5):
    """splits_final do nnU-Net: a mesma imagem, inteira ou por lado, nunca aparece no treino e na validação da mesma divisão.
    Duas imagens da mesma pessoa contam como duas: o acervo não diz de quem é cada uma."""
    grupos = sorted({c["grupo"] for c in casos}, key=lambda g: hashlib.sha256(str(g).encode()).hexdigest())
    if len(grupos) < 2:
        return []
    quantas = min(quantas, len(grupos))
    parte = {g: i % quantas for i, g in enumerate(grupos)}
    return [dict(train=[c["caso"] for c in casos if parte[c["grupo"]] != k], val=[c["caso"] for c in casos if parte[c["grupo"]] == k]) for k in range(quantas)]


def licencas_suite():
    ls = achar_local_suite()
    d = ler_json(Path(ls) / "data" / "licencas_suite.json", {}) if ls else {}
    return {i["id"]: i for i in (d or {}).get("itens", [])}


def restricao(texto):
    t = (texto or "").lower()
    if re.search(r"\bnc\b|non-?commercial|by-nc|não comercial", t):
        return "nao_comercial"
    if "by-sa" in t or "sharealike" in t:
        return "compartilha_igual"
    return ""


def indice_da(combinacoes, combinacao):
    if combinacao not in combinacoes:
        combinacoes.append(combinacao)
    return combinacoes.index(combinacao)


def fora_da_de_fora(mascaras, regioes, ml_por_voxel):
    """O motivo para pular o caso quando uma estrutura declarada dentro de outra passa do limite dela, no desenho como foi gravado."""
    ler = lambda v: np.asarray(nib.load(str(mascaras[v])).dataobj) > 0
    for v, ancestrais in regioes.ancestrais.items():
        for a in ancestrais:
            n = int((ler(v) & ~ler(a)).sum())
            if n:
                quanto = f"{n * ml_por_voxel:.2f}".replace(".", ",")
                return f"{regioes.nomes[v]} passa {quanto} mL para fora de {regioes.nomes[a]}. Na Forja, recorte a de dentro ou some ela à de fora."
    return None


def lado_das_pecas(desenho, eixo, meio):
    """(peças numeradas, vetor que diz para cada número se ela é do lado alto). A peça que cruza o plano mediano fica inteira do lado em que está a maior parte."""
    caixa = tuple(slice(int(q[0]), int(q[-1]) + 1) if len(q) else slice(0, 0) for q in
                  (np.flatnonzero(desenho.any(tuple(j for j in range(3) if j != i))) for i in range(3)))
    pecas = np.zeros(desenho.shape, np.int32)
    pecas[caixa], quantas = ndi.label(desenho[caixa], np.ones((3, 3, 3)))
    parte = lambda a, b: np.bincount(pecas[tuple(slice(a, b) if i == eixo else slice(None) for i in range(3))].ravel(), minlength=quantas + 1)
    alto = parte(meio, desenho.shape[eixo]) > parte(0, meio)
    alto[0] = False
    return pecas, alto


class Exportacao:
    def __init__(self, a):
        self.forge = Forge(dict(dados=Path(a.dados), revisor=getpass.getuser(), porta=0, config=""))
        self.proj = self.forge.projeto(a.projeto)
        if not self.proj.get("editavel"):
            raise SystemExit("Projeto somente leitura.")
        self.a = a
        self.progresso = self.proj["_pasta"] / "exportacao.json"
        self.estado = dict(inicio=datetime.now().isoformat(timespec="seconds"), fim=None, feitos=0, total=0, incluidos=0,
                           pulados=[], erro=None, destino=None, pid=os.getpid())

    def gravar(self, **campos):
        self.estado.update(campos)
        gravar_json(self.progresso, self.estado)

    def fontes_do_rotulo(self, pasta, caso, est):
        """(arquivo, status, detalhe) da máscara que entra no rótulo para a estrutura."""
        arq, estado, ficha = self.forge.elegibilidade(self.proj, pasta, caso, est)
        if estado == "duvida" and not self.a.incluir_duvida:
            arq = None
        return arq, "modelo, sem revisão" if estado == "automatico" else estado, ficha

    def um_por_vez(self, casos):
        """Cada caso com a gravação da Forja parada só enquanto ele é lido: numa exportação longa, o médico continua desenhando."""
        for c in casos:
            with trava(self.forge.dados, "revisao"):
                yield c
            # GUARDA: quem espera a trava pergunta por ela a cada décimo de segundo; sem esta folga a exportação a retoma sempre antes.
            time.sleep(.2)

    def rodar(self):
        with trava(self.proj["_pasta"], "exportacao", 0):
            import shutil
            self.temporario = None
            try:
                self._rodar()
            finally:
                if self.temporario and self.temporario.is_dir():
                    shutil.rmtree(self.temporario)

    def _rodar(self):
        proj, a = self.proj, self.a
        from forge_protocolo import validar_licenca
        validar_licenca(proj.get("licenca_alvo"), exportar=True)
        estruturas = estruturas_do_projeto(proj)
        if not estruturas or len(estruturas) > 255 or any(e["nome"].casefold() == "background" for e in estruturas):
            raise ValueError("Confira os nomes e a quantidade de estruturas.")
        cascata = bool(getattr(a, "prv_da", False))
        if cascata and not any(nome_de_arquivo(e["nome"]).upper() == "PRV_DA" for e in estruturas):
            raise ValueError("O perfil de dois canais exige o alvo PRV_DA.")
        for chave in ("modelo_base", "partida_padrao"):
            m = proj.get(chave) or {}
            if m.get("id") or m.get("modelo"):
                self.forge.conferir_licenca_derivado(dict(tarefa=m.get("id") or m.get("modelo")), proj, chave)
        raiz = dentro(self.forge.dados, "exportacao")
        raiz.mkdir(exist_ok=True)
        destino = Path(tempfile.mkdtemp(prefix=".incompleto_", dir=raiz))
        self.temporario = destino
        escolhas = json.loads(getattr(a, "prioridades", "{}"))
        if not isinstance(escolhas, dict):
            raise ValueError("Prioridades inválidas.")
        final = raiz / datetime.now().strftime("%Y%m%d-%H%M%S-%f") / f"Dataset{a.dataset:03d}_Forge"
        casos = proj.get("casos", [])
        self.gravar(total=len(casos))
        procedencia, acervos, usados_seg = [], {}, {}
        grupos, reservados = set(), set()
        itens = indice(self.forge.dados).get("imagens", [])
        for i in itens:
            if str(i.get("divisao") or "").lower() not in ("", "treino", "train", "training", "tr"):
                grupo = i.get("grupo")
                if not grupo:
                    ac = self.forge.acervo(i["acervo"])
                    origem = self.forge.imagem_caso(dict(proj, acervos_permitidos=[]), dict(acervo=ac["id"], id=i["id"]))[2]
                    grupo = grupo_imagem(nib.load(str(origem)))
                reservados.add(grupo)
        modalidades = set()
        regioes, lados = Regioes(estruturas), proj.get("cada_lado_e_um_caso")
        if lados and cascata:
            raise ValueError("O perfil de dois canais não divide a imagem em lados.")
        orientacoes = set()
        for c in casos:
            try:
                orientacoes.add(nib.aff2axcodes(nib.load(str(self.forge.imagem_caso(proj, c)[2])).affine))
            except (ValueError, OSError, KeyError, nib.filebasedimages.ImageFileError):
                pass
        misturadas = len(orientacoes) > 1
        if misturadas and cascata:
            raise ValueError("Imagens em orientações diferentes: padronize o acervo antes de exportar com dois canais.")
        n = 0
        for c in self.um_por_vez(casos):
            self.gravar(feitos=self.estado["feitos"], atual=c["id"])
            pasta = dentro(proj["_pasta"], Path("casos") / c["id"])
            fontes, falta = [], None
            try:
                ac, img_path, item = self.forge.conferir_exportacao(proj, c)
                antes = sha(img_path)
                img = nib.load(str(img_path))
                grupo = grupo_imagem(img)
                if item.get("grupo") and item["grupo"] != grupo:
                    raise ValueError("Imagem alterada desde a indexação.")
                if grupo in grupos or grupo in reservados:
                    raise ValueError("Grupo reservado para avaliação ou já incluído.")
                for est in estruturas:
                    arq, status, ficha = self.fontes_do_rotulo(pasta, c, est)
                    if arq is None:
                        vazia = ficha.get("voxels") == 0 and status in ("vazia", "duvida")
                        raise ValueError(f"{est['nome']}: " + ("máscara vazia, a confirmar na Forja" if vazia else status))
                    fontes.append((est, arq, status, ficha))
                if cascata:
                    guia = dentro(pasta, "guias/MOOSE_cardiaco.nii.gz")
                    reg = ler_json(guia.parent / "guias.json", {})
                    guia_info = reg.get(guia.name, reg)
                    if (item.get("modalidade") != "TC" or not guia.is_file() or guia_info.get("sha256_tc") != antes
                            or guia_info.get("sha256") != sha(guia) or guia_info.get("modelo") != "moose-cardiac"):
                        raise ValueError("Câmaras sem procedência confirmada para esta TC.")
                    self.forge.conferir_licenca_derivado(dict(tarefa=guia_info["modelo"]), proj, "Câmaras")
                    camaras = nib.load(str(guia))
                    if camaras.shape != img.shape or not np.allclose(camaras.affine, img.affine, atol=1e-4, rtol=0):
                        raise ValueError("Câmaras fora da grade da imagem.")
            except (ValueError, OSError, KeyError, nib.filebasedimages.ImageFileError) as erro:
                falta = str(erro)
            if falta:
                self.estado["pulados"].append(dict(caso=c["id"], motivo=falta))
                self.gravar(feitos=self.estado["feitos"] + 1)
                continue

            rotulo, combinacoes = np.zeros(img.shape[:3], np.uint16), [frozenset()]
            ordem = sorted(fontes, key=lambda x: x[0]["valor"])
            sobreposicao = []
            assinatura = hashlib.sha256(json.dumps([proj["id"], c["id"], antes], ensure_ascii=False).encode())
            detalhes = []
            for est, arq, status, ficha in ordem:
                m = nib.load(str(arq))
                if m.shape != img.shape or not np.allclose(m.affine, img.affine, atol=1e-4, rtol=0):
                    raise RuntimeError(f"{c['id']}: {arq.name} fora da grade da imagem.")
                mm = np.asarray(m.dataobj) > 0
                esperado = ficha["estruturas"][arq.name[:-7]]["sha256"] if status.startswith("modelo") else ficha["sha256"]
                if sha(arq) != esperado or ficha.get("sha256_tc") != antes:
                    raise ValueError("Origem alterada durante a exportação.")
                valor = int(est["valor"])
                assinatura.update(json.dumps([valor, est["nome"], esperado]).encode())
                for anterior in sorted({v for k in np.unique(rotulo[mm]) for v in combinacoes[k]}):
                    if regioes.podem(anterior, valor):
                        continue
                    outra = next(d for d in detalhes if d["valor"] == anterior)
                    comum = mm & np.isin(rotulo, [i for i, k in enumerate(combinacoes) if anterior in k])
                    n_vox = int(comum.sum())
                    if not n_vox:
                        continue
                    par = {int(anterior): outra["estrutura"], valor: est["nome"]}
                    chave = hashlib.sha256(assinatura.digest() + bytes([int(anterior), valor])).hexdigest()
                    vencedor = escolhas.get(chave)
                    if type(vencedor) is not int or vencedor not in par:
                        self.gravar(conflito=dict(chave=chave, caso=c["id"], opcoes=par, voxels=n_vox))
                        raise ValueError(f"{c['id']}: {outra['estrutura']} e {est['nome']} compartilham {n_vox} voxels. "
                                         "Defina a prioridade na cópia de treino ou revise os contornos.")
                    if vencedor == anterior:
                        mm[comum] = False
                    else:
                        for k in np.unique(rotulo[comum]):
                            rotulo[comum & (rotulo == k)] = indice_da(combinacoes, combinacoes[k] - {anterior})
                    assinatura.update(bytes([vencedor]))
                    sobreposicao.append(dict(estruturas=list(par.values()), voxels=n_vox, prioridade=par[vencedor]))
                for k in np.unique(rotulo[mm]):
                    rotulo[mm & (rotulo == k)] = indice_da(combinacoes, combinacoes[k] | {valor})
                det = dict(estrutura=est["nome"], valor=est["valor"], arquivo=str(arq.relative_to(proj["_pasta"])).replace("\\", "/"),
                           sha256=esperado, status=status)
                if status.startswith("modelo"):
                    det.update(motor=ficha.get("motor"), tarefa=ficha.get("tarefa"), pos_processamento=bool(ficha.get("pos_por_estrutura", {}).get(fonte_de_modelo(est)["estrutura"], ficha.get("pos_processamento"))),
                               licenca_pesos=ficha.get("licenca_modelo") or ficha.get("licenca"))
                    usados_seg.setdefault(fonte_de_modelo(est)["tarefa"], dict(ficha=ficha, n=0))["n"] += 1
                else:
                    origem = fonte_de_modelo(est)
                    if origem:
                        det.update(tarefa=origem["tarefa"], pos_processamento=bool(origem.get("pos_processamento")), licenca_pesos=origem.get("licenca"))
                    det.update(revisor=ficha.get("revisor"), fim=ficha.get("fim"), partida=(ficha.get("partida") or {}).get("tipo"),
                               arquivo_partida=Path((ficha.get("partida") or {}).get("arquivo") or "").name,
                               autoria=ficha.get("autoria"), **(dict(vazio_confirmado=True) if ficha.get("vazio_confirmado") else {}))
                detalhes.append(det)
            falta = fora_da_de_fora({int(est["valor"]): arq for est, arq, _, _ in ordem}, regioes, float(np.prod(np.linalg.norm(img.affine[:3, :3], axis=0))) / 1000)
            if falta:
                self.estado["pulados"].append(dict(caso=c["id"], motivo=falta))
                self.gravar(feitos=self.estado["feitos"] + 1)
                continue

            combinacoes = [k.union(*(regioes.ancestrais[v] for v in k)) for k in combinacoes]
            volumes = np.bincount(rotulo.ravel(), minlength=len(combinacoes))
            for d in detalhes:
                d["voxels"] = int(sum(volumes[i] for i, k in enumerate(combinacoes) if d["valor"] in k))
            if lados:
                feitos = self.por_lado(proj, c, ac, img, img_path, rotulo, combinacoes, regioes, detalhes, destino, n, antes, misturadas)
                if feitos:
                    grupos.add(grupo)
                    modalidades.add(item.get("modalidade", "TC"))
                    acervos.setdefault(ac["id"], dict(acervo=ac, n=0))["n"] += 1
                for lado in feitos:
                    procedencia.append(dict(lado, grupo=grupo, divisao=item.get("divisao"), sha256_tc=antes, sobreposicao_voxels=sobreposicao,
                                            origem=dict(acervo=ac["id"], id=c["id"], licenca=ac.get("licenca"))))
                n += len(feitos)
                self.gravar(feitos=self.estado["feitos"] + 1, incluidos=n)
                continue
            rotulo = regioes.tabela(combinacoes, volumes)[rotulo]
            n += 1
            cid = f"Forge_{n:05d}"
            grupos.add(grupo)
            canais = [img_path] + ([guia] if cascata else [])
            hashes = {}
            matriz = img.affine
            if misturadas:
                img, rotulo = na_orientacao_padrao(img, rotulo)
                matriz = img.affine
            for i, caminho in enumerate(canais):
                alvo = destino / "imagesTr" / f"{cid}_{i:04d}.nii.gz"
                if misturadas:
                    gravar_recorte(np.asarray(img.dataobj), matriz, img.header.get_xyzt_units(), 0, (0, img.shape[0]), False, 0, alvo)
                else:
                    copia_tecnica(caminho, alvo)
                hashes[alvo.name] = sha(alvo)
            if sha(img_path) != antes or (cascata and sha(guia) != guia_info["sha256"]):
                raise ValueError("Imagem alterada durante a exportação.")
            saida = nib.Nifti1Image(rotulo, matriz)
            saida.set_data_dtype(np.uint8)
            (destino / "labelsTr").mkdir(parents=True, exist_ok=True)
            nib.save(saida, str(destino / "labelsTr" / f"{cid}.nii.gz"))
            label = destino / "labelsTr" / f"{cid}.nii.gz"
            if not np.array_equal(np.asarray(nib.load(str(label)).dataobj), rotulo):
                raise ValueError("Falha ao validar o rótulo de treino.")
            hashes[label.name] = sha(label)
            modalidades.add(item.get("modalidade", "TC"))
            acervos.setdefault(ac["id"], dict(acervo=ac, n=0))["n"] += 1
            procedencia.append(dict(caso=cid, grupo=grupo, divisao=item.get("divisao"), hashes=hashes, sha256_tc=antes, origem=dict(acervo=ac["id"], id=c["id"], licenca=ac.get("licenca")), estruturas=detalhes,
                                    sobreposicao_voxels=sobreposicao))
            self.gravar(feitos=self.estado["feitos"] + 1, incluidos=n)
        if not n:
            raise SystemExit("Nenhum caso pronto: cada caso precisa de todas as estruturas desenhadas revisadas e das segmentações das estruturas que vêm de modelo. Veja os pulados.")
        canal = "CT" if modalidades <= {"TC"} else "MR" if modalidades <= {"RM"} else "noNorm"
        if len({c["caso"] for c in procedencia}) != n:
            raise ValueError("Casos repetidos na exportação.")
        if divisoes(procedencia):
            gravar_json(destino / "splits_final.json", divisoes(procedencia))
        gravar_json(destino / "dataset.json", dict(channel_names={"0": canal, "1": "noNorm"} if cascata else {"0": canal}, **regioes.dataset(), numTraining=n, file_ending=".nii.gz",
                                                   name="Forge", description="Local training dataset", licence=proj.get("licenca_alvo"),
                                                   reference="THE FORGE, Local Suite", release=proj.get("versao")))
        auditoria = dict(projeto=proj["id"], nome=proj["nome"], versao=proj.get("versao"),
                                                       gerado_em=datetime.now().isoformat(timespec="seconds"), aviso=AVISO,
                                                       estruturas=estruturas, segmentacoes=proj.get("segmentacoes", []), casos=procedencia,
                                                       pulados=self.estado["pulados"])
        (destino / "LICENCAS.md").write_text(self.licencas(estruturas, acervos, usados_seg, n, self.redes_dos_rascunhos(procedencia)), encoding="utf-8")
        for caso in procedencia:
            for nome, digest in caso["hashes"].items():
                pasta = "labelsTr" if nome == caso["caso"] + ".nii.gz" else "imagesTr"
                if sha(destino / pasta / nome) != digest:
                    raise ValueError("Arquivo final divergente.")
        final.parent.mkdir()
        gravar_json(final.parent / "auditoria_local.json", auditoria)
        publico = []
        for caso in procedencia:
            detalhes = [{k: d[k] for k in ("estrutura", "valor", "sha256", "status", "voxels", "vazio_confirmado", "tarefa",
                                           "pos_processamento", "licenca_pesos") if k in d} for d in caso["estruturas"]]
            publico.append(dict(**{k: caso[k] for k in ("lado", "espelhado") if k in caso}, caso=caso["caso"], grupo=caso["grupo"], divisao=caso["divisao"], hashes=caso["hashes"],
                                 origem=dict(acervo=caso["origem"]["acervo"], licenca=caso["origem"]["licenca"]),
                                 sha256_tc=caso["sha256_tc"], estruturas=detalhes, sobreposicao_voxels=caso["sobreposicao_voxels"]))
        gravar_json(destino / "procedencia.json", dict(casos=publico, aviso=AVISO, gerado_em=auditoria["gerado_em"]))
        destino.rename(final)
        self.gravar(fim=datetime.now().isoformat(timespec="seconds"), atual=None, destino=str(final))
        print(f"{n} casos em {final}")

    def por_lado(self, proj, caso, ac, img, img_path, rotulo, combinacoes, regioes, detalhes, destino, n, antes, misturadas):
        """Um caso de treino para cada lado do corpo em que todas as estruturas foram desenhadas."""
        mapa = pasta_derivada(self.forge.dados, ac["id"], caso.get("original") or caso["id"]) / "orgaos.nii.gz"
        opcoes = proj["cada_lado_e_um_caso"] if isinstance(proj["cada_lado_e_um_caso"], dict) else {}
        ossos = opcoes.get("orgaos") or (proj.get("regiao_trabalho") or {}).get("orgaos") or []
        tabela = {v: o["chave"] for v, o in (ler_json(self.forge.dados / "derivados/orgaos.json", {}) or {}).items() if o["chave"] in ossos}
        pular = lambda motivo: self.estado["pulados"].append(dict(caso=caso["id"], motivo=motivo))
        if not mapa.is_file() or not tabela:
            pular("sem mapa de órgãos para achar o plano mediano")
            return []
        try:
            orgaos = nib.load(str(mapa))
            na_grade = orgaos.shape == img.shape and np.allclose(orgaos.affine, img.affine, atol=1e-2, rtol=0)
            orgaos = np.asarray(orgaos.dataobj)
        except (ValueError, OSError, EOFError, zlib.error, nib.filebasedimages.ImageFileError):
            pular("mapa de órgãos ilegível; monte os derivados desta imagem outra vez")
            return []
        if not na_grade:
            pular("mapa de órgãos fora da grade da imagem")
            return []
        if misturadas:
            orgaos = na_orientacao_padrao(img, orgaos)[1]
            img, rotulo = na_orientacao_padrao(img, rotulo)
        eixo, para_direita = eixo_lateral(img.affine)
        try:
            meio = coluna_mediana(orgaos, tabela, eixo)
        except ValueError as erro:
            pular(str(erro))
            return []
        total, sobra = img.shape[eixo], int(round(float(opcoes.get("margem_mm", 40)) / float(np.linalg.norm(img.affine[:3, eixo]))))
        valores = regioes.tabela(combinacoes, np.bincount(rotulo.ravel(), minlength=len(combinacoes)))
        dados, saida = np.asarray(img.dataobj), []
        pecas, no_alto = lado_das_pecas(rotulo > 0, eixo, meio)
        for lado in ("direito", "esquerdo"):
            alto = (lado == "direito") == para_direita
            so_este = np.where(no_alto[pecas] == alto, rotulo, 0).astype(rotulo.dtype)
            volumes = np.bincount(so_este.ravel(), minlength=len(combinacoes))
            deste = {d["valor"]: int(sum(volumes[i] for i, k in enumerate(combinacoes) if d["valor"] in k)) for d in detalhes}
            if not any(deste.values()):
                continue
            faltam = [d["estrutura"] for d in detalhes if not deste[d["valor"]] and not d.get("vazio_confirmado")]
            if faltam:
                pular(f"lado {lado} incompleto: falta {', '.join(faltam)}")
                continue
            faixa = (max(0, meio - sobra), total) if alto else (0, min(total, meio + sobra))
            dentro_da_faixa = so_este[tuple(slice(*faixa) if i == eixo else slice(None) for i in range(3))]
            if np.count_nonzero(dentro_da_faixa) != np.count_nonzero(so_este):
                pular(f"lado {lado}: o desenho passa do plano mediano mais do que a margem")
                continue
            cid, espelhar = f"Forge_{n + len(saida) + 1:05d}", lado == "esquerdo"
            img_saida, rot_saida = destino / "imagesTr" / f"{cid}_0000.nii.gz", destino / "labelsTr" / f"{cid}.nii.gz"
            gravar_recorte(dados, img.affine, img.header.get_xyzt_units(), eixo, faixa, espelhar, meio, img_saida)
            gravar_recorte(valores[so_este], img.affine, img.header.get_xyzt_units(), eixo, faixa, espelhar, meio, rot_saida)
            saida.append(dict(caso=cid, lado=lado, espelhado=espelhar, colunas=[int(faixa[0]), int(faixa[1])], coluna_mediana=meio,
                              hashes={img_saida.name: sha(img_saida), rot_saida.name: sha(rot_saida)}, estruturas=[dict(d, voxels=deste[d["valor"]]) for d in detalhes]))
        if sha(img_path) != antes:
            raise ValueError("Imagem alterada durante a exportação.")
        if not saida and not any(p["caso"] == caso["id"] for p in self.estado["pulados"]):
            pular("nenhum lado desenhado")
        return saida

    def redes_dos_rascunhos(self, procedencia):
        """As redes que fizeram os rascunhos corrigidos pelo médico, pela ficha que mora ao lado de cada rascunho.

        O desenho que continuou de uma revisão, ou de uma receita sobre o rascunho, ainda deve à rede em que tudo começou.
        """
        redes = {}
        codigos = {e["nome"]: arquivos_da_estrutura(self.proj, e)["codigo"] for e in estruturas_do_projeto(self.proj)}
        for caso in procedencia:
            pasta = self.proj["_pasta"] / "casos" / caso["origem"]["id"]
            fichas = {f.get("arquivo"): f for f in (ler_json(p, {}) for origem in ("automatico", "guardada") for p in sorted((pasta / origem).glob("ficha*.json")))}
            for est in caso["estruturas"]:
                tipo, nome = est.get("partida"), est.get("arquivo_partida")
                if tipo == "revisao_anterior":
                    primeira = ler_json(pasta / codigos[est["estrutura"]], {}).get("primeira_partida") or {}
                    tipo, nome = primeira.get("tipo"), Path(primeira.get("arquivo") or "").name
                if tipo != "rascunho_ia":
                    continue
                ficha = fichas.get(nome) or {}
                if ficha.get("partiu_de") and not ficha.get("do_zero"):
                    ficha = fichas.get(Path(ficha["partiu_de"]).name) or {}
                for r in ficha.get("redes", []):
                    redes.setdefault(r["nome"], dict(r, estruturas=set()))["estruturas"].add(est["estrutura"])
        return redes

    def licencas(self, estruturas, acervos, usados_seg, n, redes=None):
        proj = self.proj
        cat = {m["id"]: m for m in forge_modelos.catalogo(achar_local_suite())}
        suite = licencas_suite()
        linhas = ["# Licenças e procedência", "",
                  f"Gerado pela THE FORGE em {datetime.now():%d/%m/%Y %H:%M}, com {n} {'caso' if n == 1 else 'casos'}. {AVISO}", "",
                  "## Licença pretendida para o modelo", "",
                  f"{proj.get('licenca_alvo', '—')}. Ela só vale se couber em tudo o que vem abaixo: a condição mais restritiva manda.", "",
                  "## Imagens", "", "| Acervo | Casos | Licença | Atribuição | Fonte |", "|---|---|---|---|---|"]
        restricoes = []
        for aid, d in acervos.items():
            ac = d["acervo"]
            linhas.append(f"| {ac.get('nome', aid)} | {d['n']} | {ac.get('licenca', '—')} | {ac.get('atribuicao', '')} | {ac.get('fonte', '')} |")
            restricoes.append((restricao(ac.get("licenca")), f"imagens de {ac.get('nome', aid)} ({ac.get('licenca')})"))
            if ac.get("classe_licenca") == "propria":
                restricoes.append(("propria", f"imagens próprias de {ac.get('nome', aid)}"))
        linhas += ["", "## Rótulos", "", "| Estrutura | Valor | Origem |", "|---|---|---|"]
        componentes = {}

        def componente(chave, nome, papel, licenca, autoria="", fonte=""):
            c = componentes.setdefault(chave, dict(nome=nome, papeis=set(), licenca=licenca, autoria=autoria, fonte=fonte))
            c["papeis"].add(papel)
            restricoes.append((restricao(licenca), f"{nome} ({licenca})") if papel != "guia (só orienta o desenho)" else ("", ""))

        def modelo(tarefa, papel, licenca=""):
            m, s = cat.get(tarefa), suite.get(tarefa) or {}
            fonte = (m or {}).get("repositorio") or ((s.get("fontes") or [{}])[0].get("url", ""))
            componente(tarefa, (m or {}).get("nome") or s.get("titulo") or tarefa, papel,
                       (m or {}).get("licenca_pesos") or s.get("licenca_pesos") or licenca or "verificar", s.get("autoria", ""), fonte)

        for e in sorted(estruturas, key=lambda e: e["valor"]):
            fonte = fonte_de_modelo(e)
            if e.get("origem") == "modelo":
                origem = f"modelo {fonte['tarefa']}, estrutura {fonte.get('nome_original') or fonte['estrutura']}, renomeada" + (
                    ", revisada na Forja" if e.get("revisar") else ", sem revisão")
                modelo(fonte["tarefa"], "rótulo de treino", fonte.get("licenca", ""))
            else:
                origem = "desenhada e revisada na Forja"
                if fonte:
                    origem += f", a partir do rascunho de {fonte['tarefa']} ({fonte.get('nome_original') or fonte['estrutura']})"
                    modelo(fonte["tarefa"], "rascunho de partida", fonte.get("licenca", ""))
            linhas.append(f"| {e['nome']} | {e['valor']} | {origem} |")
        pp = proj.get("partida_padrao") or {}
        if pp.get("modelo"):
            modelo(pp["modelo"], "rascunho de partida", pp.get("licenca_pesos", ""))
        if (proj.get("modelo_base") or {}).get("id"):
            modelo(proj["modelo_base"]["id"], "pesos iniciais do ajuste fino", proj["modelo_base"].get("licenca_pesos", ""))
        for g in proj.get("guias", []):
            if g["id"] in cat:
                modelo(g["id"], "guia (só orienta o desenho)")
        if getattr(self.a, "prv_da", False):
            modelo("moose-cardiac", "segundo canal do treino")
        for nome, r in sorted((redes or {}).items()):
            componente(nome, nome, f"rascunho de partida: {r.get('uso') or 'alvo'}, em {', '.join(sorted(r['estruturas']))}", r.get("licenca") or "verificar", "", r.get("fonte", ""))
        etapas = [e.get("tipo") for e in (proj.get("lote") or {}).get("etapas", []) if isinstance(e, dict)]
        acabamento = (any(d["ficha"].get("pos_processamento") for d in usados_seg.values())
                       or any((fonte_de_modelo(e) or {}).get("pos_processamento") for e in estruturas))
        linhas += ["", "## Modelos e código no caminho do rótulo", "", "| Componente | Papel | Licença | Autoria | Fonte |", "|---|---|---|---|---|"]
        for c in componentes.values():
            linhas.append(f"| {c['nome']} | {', '.join(sorted(c['papeis']))} | {c['licenca']} | {c['autoria']} | {c['fonte']} |")
        extras = [(ACABAMENTO, "acabamento das segmentações automáticas")] if acabamento else []
        if "prv_da" in etapas:
            extras.append((PRV_DA, "rascunho de partida"))
        extras += [(FORGE, "montagem e exportação"), (NNUNET, "treino")]
        for c, papel in extras:
            linhas.append(f"| {c['nome']} | {papel} | {c['licenca']} | {c['autoria']} | {c['fonte']} |")
        linhas += ["", "## O que isso impõe ao modelo novo", ""]
        nc = sorted({t for r, t in restricoes if r == "nao_comercial"})
        sa = sorted({t for r, t in restricoes if r == "compartilha_igual"})
        propria = sorted({t for r, t in restricoes if r == "propria"})
        if nc:
            linhas.append("- **Não comercial**, por: " + "; ".join(nc) + ".")
        if sa:
            linhas.append("- **CC BY-SA 4.0** obrigatória para o modelo derivado, por: " + "; ".join(sa) + ".")
        if propria:
            linhas.append("- Uso de " + "; ".join(propria) + " só com autorização do serviço, que é o controlador do dado.")
        linhas.append("- Confira as atribuições, os termos das fontes e o uso pretendido antes de compartilhar.")
        linhas.append("- Atribuição: cite os acervos e os modelos acima na documentação do modelo novo.")
        linhas.append("- Guia só orienta o desenho e não torna o modelo novo um derivado dos pesos dela; fica registrada por transparência.")
        return "\n".join(linhas) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", required=True)
    ap.add_argument("--projeto", required=True)
    ap.add_argument("--dataset", type=int, default=501, help="número do Dataset do nnU-Net (padrão 501)")
    ap.add_argument("--prv-da", action="store_true")
    ap.add_argument("--incluir-duvida", action="store_true")
    ap.add_argument("--prioridades", default="{}")
    ex = Exportacao(ap.parse_args())
    try:
        ex.rodar()
    except (Exception, SystemExit) as e:
        ex.gravar(erro=str(e) or type(e).__name__, fim=datetime.now().isoformat(timespec="seconds"))
        print("Falhou:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
