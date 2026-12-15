"""Monta, a partir de um projeto da THE FORGE, o conjunto de treino no formato do nnU-Net v2.

Entram os casos em que toda estrutura desenhada está revisada e toda estrutura vinda de outro modelo tem a máscara
da segmentação automática. Cada estrutura vira um valor no rótulo, com o nome que ela tem no modelo novo; onde duas
se sobrepõem, a exportação requer uma escolha explícita, registrada sem alterar nenhuma máscara original.

Saída em <dados>/exportacao/<data>/Dataset<NNN>_Forge/: imagesTr, labelsTr, dataset.json,
procedencia.json e LICENCAS.md, com a licença de cada imagem, de cada peso que gerou rótulo ou rascunho e do
código que entrou no caminho. O progresso vai para exportacao.json, na pasta do projeto.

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
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
# GUARDA: o Python embarcado da Local Suite usa ._pth e não põe a pasta do script no sys.path.
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import nibabel as nib
import numpy as np

import forge_modelos
import tempfile
from forge_integridade import copia_tecnica, dentro, grupo_imagem, licenca_publica, trava
from forge_servidor import (indice, Forge, achar_local_suite, arquivos_da_estrutura, caminho_imagem, estruturas_do_projeto,
                            fonte_de_modelo, gravar_json, item_do_indice, ler_json, nome_de_arquivo)

AVISO = "Toda saída de IA é rascunho sujeito a revisão médica. O modelo treinado com este conjunto não é dispositivo médico."
ACABAMENTO = dict(nome="Acabamento da Local Suite (suavizações e pós-processamento)", licenca="Apache-2.0 (código, sem pesos)",
                  autoria="Dr. Henrique Braga e colaboradores, Local Suite", fonte="Dr. Henrique Braga")
PRV_DA = dict(nome="PRV da descendente anterior (traçado algorítmico pelo sulco interventricular)", licenca="Apache-2.0 (código, sem pesos treinados)",
              autoria="Dr. Henrique Braga, Local Suite", fonte="Dr. Henrique Braga")
FORGE = dict(nome="THE FORGE (montagem da coorte, desenho e exportação)", licenca="Apache-2.0", autoria="Dr. Henrique Braga",
             fonte="Dr. Henrique Braga")
NNUNET = dict(nome="nnU-Net v2 (treino)", licenca="Apache-2.0", autoria="Isensee F. et al., DKFZ", fonte="https://github.com/MIC-DKFZ/nnUNet")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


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

    def rodar(self):
        with trava(self.proj["_pasta"], "exportacao", 0), trava(self.forge.dados, "revisao"):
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
        n = 0
        for c in casos:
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
                        raise ValueError(f"{est['nome']}: {status}")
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
            rotulo = np.zeros(img.shape[:3], np.uint8)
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
                for anterior in np.unique(rotulo[mm]):
                    if not anterior:
                        continue
                    outra = next(d for d in detalhes if d["valor"] == anterior)
                    comum = mm & (rotulo == anterior)
                    n_vox = int(comum.sum())
                    par = {int(anterior): outra["estrutura"], valor: est["nome"]}
                    chave = hashlib.sha256(assinatura.digest() + bytes([int(anterior), valor])).hexdigest()
                    vencedor = escolhas.get(chave)
                    if type(vencedor) is not int or vencedor not in par:
                        self.gravar(conflito=dict(chave=chave, caso=c["id"], opcoes=par, voxels=n_vox))
                        raise ValueError(f"{c['id']}: {outra['estrutura']} e {est['nome']} compartilham {n_vox} voxels. "
                                         "Defina a prioridade na cópia de treino ou revise os contornos.")
                    if vencedor == anterior:
                        mm[comum] = False
                    assinatura.update(bytes([vencedor]))
                    sobreposicao.append(dict(estruturas=list(par.values()), voxels=n_vox, prioridade=par[vencedor]))
                rotulo[mm] = valor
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
                               autoria=ficha.get("autoria"))
                detalhes.append(det)
            volumes = np.bincount(rotulo.ravel(), minlength=256)
            for d in detalhes:
                d["voxels"] = int(volumes[d["valor"]])
            n += 1
            cid = f"Forge_{n:05d}"
            grupos.add(grupo)
            canais = [img_path] + ([guia] if cascata else [])
            hashes = {}
            for i, caminho in enumerate(canais):
                alvo = destino / "imagesTr" / f"{cid}_{i:04d}.nii.gz"
                copia_tecnica(caminho, alvo)
                hashes[alvo.name] = sha(alvo)
            if sha(img_path) != antes or (cascata and sha(guia) != guia_info["sha256"]):
                raise ValueError("Imagem alterada durante a exportação.")
            saida = nib.Nifti1Image(rotulo, img.affine)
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
        rotulos = {"background": 0, **{e["nome"]: int(e["valor"]) for e in sorted(estruturas, key=lambda e: e["valor"])}}
        gravar_json(destino / "dataset.json", dict(channel_names={"0": canal, "1": "noNorm"} if cascata else {"0": canal}, labels=rotulos, numTraining=n, file_ending=".nii.gz",
                                                   name="Forge", description="Local training dataset", licence=proj.get("licenca_alvo"),
                                                   reference="THE FORGE, Local Suite", release=proj.get("versao")))
        auditoria = dict(projeto=proj["id"], nome=proj["nome"], versao=proj.get("versao"),
                                                       gerado_em=datetime.now().isoformat(timespec="seconds"), aviso=AVISO,
                                                       estruturas=estruturas, segmentacoes=proj.get("segmentacoes", []), casos=procedencia,
                                                       pulados=self.estado["pulados"])
        (destino / "LICENCAS.md").write_text(self.licencas(estruturas, acervos, usados_seg, n), encoding="utf-8")
        for caso in procedencia:
            for nome, digest in caso["hashes"].items():
                pasta = "labelsTr" if nome == caso["caso"] + ".nii.gz" else "imagesTr"
                if sha(destino / pasta / nome) != digest:
                    raise ValueError("Arquivo final divergente.")
        final.parent.mkdir()
        gravar_json(final.parent / "auditoria_local.json", auditoria)
        publico = []
        for caso in procedencia:
            detalhes = [{k: d[k] for k in ("estrutura", "valor", "sha256", "status", "voxels", "tarefa",
                                           "pos_processamento", "licenca_pesos") if k in d} for d in caso["estruturas"]]
            publico.append(dict(caso=caso["caso"], grupo=caso["grupo"], divisao=caso["divisao"], hashes=caso["hashes"],
                                 origem=dict(acervo=caso["origem"]["acervo"], licenca=caso["origem"]["licenca"]),
                                 sha256_tc=caso["sha256_tc"], estruturas=detalhes, sobreposicao_voxels=caso["sobreposicao_voxels"]))
        gravar_json(destino / "procedencia.json", dict(casos=publico, aviso=AVISO, gerado_em=auditoria["gerado_em"]))
        destino.rename(final)
        self.gravar(fim=datetime.now().isoformat(timespec="seconds"), atual=None, destino=str(final))
        print(f"{n} casos em {final}")

    def licencas(self, estruturas, acervos, usados_seg, n):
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
    except (SystemExit, RuntimeError, ValueError, OSError) as e:
        ex.gravar(erro=str(e), fim=datetime.now().isoformat(timespec="seconds"))
        print("Falhou:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
