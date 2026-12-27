"""Roda em lote, com os modelos abertos da Local Suite, as etapas de preparo de um projeto da The Forge.

As etapas vêm de projeto.json ("lote": {"etapas": [...]}) e rodam em ordem, caso a caso, só onde a saída falta:

- modelo: um modelo nnU-Net de pesos publicados do catálogo (forge_modelos.py) grava as guias do caso;
- pericardio: o pericárdio corrigido, montado como o Heart_ai da Local Suite (pericardio_ts.py);
- prv_da: o rascunho do PRV_DA pelo sulco interventricular anterior (da_sulco.py);
- partida_modelo: um rótulo de um modelo aberto vira o rascunho que a pessoa corrige;
- segmentacao (com --segmentar): as segmentações automáticas do projeto, uma máscara por estrutura em
  casos/<caso>/segmentacao/<tarefa>/, como grava a fila da Local Suite. É a reserva para quando a The Forge roda fora
  da Local Suite, sem o acabamento dela.

Cada saída leva um registro de procedência (motor, licença, hash dos pesos e da TC). O progresso fica em
lote_guias.json, na pasta do projeto, para a interface acompanhar.

Uso: python forge_lote.py --dados <raiz FORGE_RT_DADOS> --projeto <id> [--casos id ...] [--segmentar] [--threads N]
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import os
import subprocess
import time
import traceback
from datetime import datetime
from pathlib import Path

import nibabel as nib
import numpy as np

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))  # GUARDA: o Python embarcado da Local Suite tem ._pth e ignora a pasta do script
import forge_protocolo
import forge_modelos  # noqa: E402
from forge_integridade import dentro, trava
from forge_servidor import Forge, referencia_caso, achar_local_suite, gravar_json, ler_json  # noqa: E402
from forge_servidor import nome_de_arquivo as nome_seguro  # noqa: E402

# GUARDA: projetos antigos declaram {"motor": "moose_cardiaco"}; continua valendo como a etapa de modelo abaixo
ETAPA_MOOSE = dict(tipo="modelo", modelo="moose-cardiac", arquivo="guias/MOOSE_cardiaco.nii.gz")
MOTORES = {"moose_cardiaco": dict(nome="MOOSE clin_ct_cardiac", licenca_modelo="CC BY 4.0", arquivo="MOOSE_cardiaco.nii.gz")}

SCRIPT_MAX_S = 3600


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def etapas_do_projeto(proj, segmentar=False):
    if segmentar:
        return [dict(tipo="segmentacao", modelo=s["tarefa"], rotulos=s.get("estruturas") or None,
                     pos_por_estrutura=s.get("pos_por_estrutura", {}), pos_processamento=bool(s.get("pos_processamento"))) for s in proj.get("segmentacoes") or []]
    cfg = proj.get("lote") or {}
    if cfg.get("etapas"):
        return [ETAPA_MOOSE if e == "moose_cardiaco" else dict(e) for e in cfg["etapas"]]
    # GUARDA: só o projeto antigo, de uma camada, tinha o MOOSE como lote implícito; o de várias estruturas declara tudo
    return [] if proj.get("estruturas") else [ETAPA_MOOSE]


def saida_da_etapa(etapa, proj):
    if etapa.get("arquivo"):
        return etapa["arquivo"]
    if etapa["tipo"] == "modelo":
        return f"guias/{etapa['modelo']}.nii.gz"
    if etapa["tipo"] == "pericardio":
        return "guias/pericardio_corrigido.nii.gz"
    if etapa["tipo"] == "prv_da":
        return "rascunho_ia/PRV_DA_rascunho.nii.gz"
    if etapa["tipo"] == "segmentacao":
        return f"segmentacao/{nome_seguro(etapa['modelo'])}/ficha.json"
    if etapa["tipo"] == "partida_modelo":
        return "rascunho_ia/" + nome_de_arquivo(proj.get("camada_editavel", {}).get("nome", "Estrutura")) + ".nii.gz"
    raise ValueError(f"Etapa desconhecida: {etapa['tipo']}")


def nome_de_arquivo(texto):
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_") or "Estrutura"


def nome_da_etapa(etapa):
    return {"modelo": f"modelo {etapa.get('modelo')}", "pericardio": "pericárdio corrigido",
            "prv_da": "rascunho do PRV_DA", "partida_modelo": f"rascunho de {etapa.get('modelo')}",
            "segmentacao": f"segmentação {etapa.get('modelo')}"}.get(etapa["tipo"], etapa["tipo"])


def pendencias(proj, pasta, so=None, segmentar=False, forge=None):
    """(caso, etapa) onde a saída da etapa ainda não existe, na ordem das etapas."""
    saida = []
    for etapa in etapas_do_projeto(proj, segmentar):
        rel = saida_da_etapa(etapa, proj)
        for c in proj.get("casos", []):
            if so and c["id"] not in so:
                continue
            if etapa["tipo"] in ("prv_da", "partida_modelo") and c.get("partida"):
                continue
            if etapa["tipo"] == "segmentacao":
                if forge is None or not forge.segmentacao_valida(proj, c, etapa["modelo"], etapa.get("rotulos")):
                    saida.append((c, etapa))
            elif not (pasta / "casos" / c["id"] / rel).is_file():
                saida.append((c, etapa))
    return saida


class Modelo:
    """Um modelo nnU-Net do catálogo, carregado uma vez por lote."""

    def __init__(self, local_suite, modelo_id, threads):
        import torch
        self.trein, folds = forge_modelos.treinador(local_suite, modelo_id)
        self.id = modelo_id
        self.info = next(m for m in forge_modelos.catalogo(local_suite) if m["id"] == modelo_id)
        plans = json.loads((self.trein / "plans.json").read_text(encoding="utf-8"))
        # GUARDA: com SimpleITKIO o peso foi treinado com o volume em (z, y, x); com NibabelIO, em (x, y, z)
        self.transpor = "SimpleITK" in str(plans.get("image_reader_writer", "SimpleITKIO"))
        self.sha_pesos = sha(self.trein / folds[0] / "checkpoint_final.pth")
        for chave in ("nnUNet_raw", "nnUNet_results", "nnUNet_preprocessed"):
            os.environ.setdefault(chave, str(self.trein))
        from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
        torch.set_num_threads(threads)

        self.rede = nnUNetPredictor(use_mirroring=False, device=torch.device("cpu"), allow_tqdm=False)
        self.rede.initialize_from_trained_model_folder(str(self.trein), use_folds=tuple(f.replace("fold_", "") for f in folds),
                                                      checkpoint_name="checkpoint_final.pth")

    def prever(self, vol, zoom):
        if self.transpor:
            return self.rede.predict_single_npy_array(np.ascontiguousarray(vol.T[None]), {"spacing": [float(z) for z in zoom[::-1]]}).T
        return self.rede.predict_single_npy_array(np.ascontiguousarray(vol[None]), {"spacing": [float(z) for z in zoom]})


class Lote:
    def __init__(self, a):
        self.dados = a.dados
        self.forge = Forge(dict(dados=self.dados))
        self.proj = self.forge.projeto(a.projeto)
        self.pasta = self.proj["_pasta"]
        self.proj_arq = self.pasta / "projeto.json"
        self.cfg = self.proj.get("lote") or {}
        self.acervos = {ac["id"]: ac for ac in ler_json(a.dados / "acervo" / "acervos.json")["acervos"]}
        self.progresso = self.pasta / "lote_guias.json"
        self.threads = a.threads
        self.so = set(a.casos or [])
        self.segmentar = bool(getattr(a, "segmentar", False))
        self.modelos = {}

    def caminhos(self, caso):
        return self.forge.imagem_caso(self.proj, caso)

    def rodar(self):
        with trava(self.pasta, "lote", espera=0):
            self._rodar()

    def _rodar(self):
        ls = achar_local_suite()
        if ls is None:
            raise SystemExit("Local Suite não encontrada: o lote usa os modelos abertos dela.")
        self.ls = ls
        fila = pendencias(self.proj, self.pasta, self.so, self.segmentar, self.forge)
        estado = dict(motor=", ".join(nome_da_etapa(e) for e in etapas_do_projeto(self.proj, self.segmentar)),
                      inicio=datetime.now().isoformat(timespec="seconds"), total=len(fila), feitos=0, atual=None,
                      falhas=[], fim=None, pid=os.getpid())
        gravar_json(self.progresso, estado)
        for caso, etapa in fila:
            estado["atual"] = f"{caso['id']} · {nome_da_etapa(etapa)}"
            gravar_json(self.progresso, estado)
            try:
                t0 = time.time()
                getattr(self, "etapa_" + etapa["tipo"])(caso, etapa)
                print(f"{caso['id']} {etapa['tipo']}: {time.time() - t0:.1f} s", flush=True)
            except Exception as e:  # noqa: BLE001 - registra e segue para o próximo
                estado["falhas"].append(dict(caso=caso["id"], etapa=etapa["tipo"], erro=str(e)[:300]))
                traceback.print_exc()
            estado["feitos"] += 1
            gravar_json(self.progresso, estado)
        estado["atual"] = None
        estado["fim"] = datetime.now().isoformat(timespec="seconds")
        gravar_json(self.progresso, estado)


    def mapa_do_modelo(self, caso, modelo_id):
        """Roda o modelo no caso (recortado pela região de trabalho) e devolve o mapa na grade nativa."""
        if modelo_id not in self.modelos:
            self.modelos[modelo_id] = Modelo(self.ls, modelo_id, self.threads)
        mod = self.modelos[modelo_id]
        ac, pasta_acervo, tc_path = self.caminhos(caso)
        self.forge.conferir_licenca_derivado({"tarefa": modelo_id}, self.proj, modelo_id)
        hash_tc = sha(tc_path)
        ct = nib.load(str(tc_path))
        para_ras = nib.orientations.io_orientation(ct.affine)
        volta = nib.orientations.ornt_transform(nib.orientations.axcodes2ornt(("R", "A", "S")), para_ras)
        vol = nib.orientations.apply_orientation(np.asarray(ct.dataobj), para_ras)
        zoom = nib.affines.voxel_sizes(ct.affine @ nib.orientations.inv_ornt_aff(para_ras, ct.shape))
        referencia = self.cfg.get("referencia", self.proj.get("regiao_trabalho"))
        ref_path, valores = referencia_caso(self.dados, ac, caso, referencia)
        caixa = tuple(slice(0, s) for s in vol.shape)
        if ref_path and ref_path.is_file():
            self.forge.conferir_origem(self.proj, ref_path, pasta_acervo)
            base = nib.load(str(ref_path))
            if base.shape != ct.shape or not np.allclose(base.affine, ct.affine, rtol=0, atol=1e-4):
                raise ValueError("Referência fora da grade da imagem.")
            arr = np.asarray(base.dataobj)
            ref = nib.orientations.apply_orientation(np.isin(arr, valores) if valores else arr > 0, para_ras)
            if ref.any():
                m = [int(x) for x in np.ceil(float(self.cfg.get("margem_mm", 30)) / zoom)]
                lim = []
                for d in range(3):
                    ix = np.flatnonzero(ref.any(axis=tuple(i for i in range(3) if i != d)))
                    lim.append(slice(max(int(ix[0]) - m[d], 0), min(int(ix[-1]) + m[d] + 1, vol.shape[d])))
                caixa = tuple(lim)
        t0 = time.time()
        mapa = mod.prever(np.asarray(vol[caixa], dtype=np.float32), zoom)
        cheio = np.zeros(vol.shape, np.uint8)
        cheio[caixa] = mapa.astype(np.uint8)
        nativo = nib.orientations.apply_orientation(cheio, volta)
        if sha(tc_path) != hash_tc:
            raise ValueError("A imagem mudou durante a segmentação.")
        registro = dict(caso=caso["id"], projeto=self.proj["id"], motor=mod.info["nome"], modelo=modelo_id, licenca_modelo=mod.info["licenca_pesos"],
                        licenca_codigo=mod.info["licenca_codigo"], repositorio=mod.info["repositorio"],
                        sha256_pesos=mod.sha_pesos, acervo=caso["acervo"], licenca_tc=ac.get("licenca"), tc=tc_path.name,
                        sha256_tc=hash_tc, caixa_ras=[[int(s.start), int(s.stop)] for s in caixa],
                        referencia=referencia if ref_path and ref_path.is_file() else None, margem_mm=self.cfg.get("margem_mm", 30),
                        rotulos=mod.info["rotulos"], segundos_cpu=round(time.time() - t0, 1),
                        gerado_em=datetime.now().isoformat(timespec="seconds"), gerado_por="The Forge, forge_lote.py")
        return nativo, ct, registro

    def gravar(self, destino, arr, ct):
        destino.parent.mkdir(parents=True, exist_ok=True)
        img = nib.Nifti1Image(arr.astype(np.uint8), ct.affine)
        img.set_data_dtype(np.uint8)
        tmp = destino.with_name("_" + destino.name)
        nib.save(img, str(tmp))
        os.replace(tmp, destino)

    def etapa_modelo(self, caso, etapa):
        mapa, ct, registro = self.mapa_do_modelo(caso, etapa["modelo"])
        destino = self.pasta / "casos" / caso["id"] / saida_da_etapa(etapa, self.proj)
        self.gravar(destino, mapa, ct)
        registro.update(arquivo=destino.name, sha256=sha(destino),
                        voxels={v: int((mapa == int(k)).sum()) for k, v in registro["rotulos"].items()})
        reg_arq = destino.parent / "guias.json"
        todos = ler_json(reg_arq, {})
        # GUARDA: o guias.json antigo era um registro único do MOOSE; vira um dicionário por arquivo
        if "arquivo" in todos:
            todos = {todos["arquivo"]: todos}
        todos[destino.name] = registro
        gravar_json(reg_arq, todos)

    def etapa_segmentacao(self, caso, etapa):
        """Uma máscara por estrutura, na grade da TC, e a ficha com a procedência: o mesmo formato da fila da Local Suite."""
        modos = etapa.get("pos_por_estrutura") or {}
        if etapa["modelo"].startswith("suite_"):
            mascaras, ct, registro = forge_protocolo.segmentar(self, caso, etapa)
        else:
            mapa, ct, registro = self.mapa_do_modelo(caso, etapa["modelo"])
            quero = set(etapa.get("rotulos") or [])
            selecionadas = [(v, n) for v, n in registro["rotulos"].items() if not quero or n in quero or v in quero]
            modos = {n: modos.get(n, bool(etapa.get("pos_processamento"))) for _, n in selecionadas}
            acabadas = {}
            if any(modos.values()):
                if not forge_protocolo.codigo_suite(self.ls):
                    raise ValueError("Pós-processamento indisponível nesta instalação.")
                import SimpleITK as sitk
                ref = sitk.ReadImage(str(self.caminhos(caso)[2]))
                brutas = {n: (mapa == int(v)).T for v, n in selecionadas}
                alvos = [n for n in brutas if modos[n]]
                acabadas = {k: m.T for k, m in forge_protocolo.acabamento(brutas, alvos, ref, "TC")}
                if set(alvos) - set(acabadas):
                    raise ValueError("O acabamento não devolveu todas as estruturas solicitadas.")
            mascaras = ((v, n, acabadas[n] if modos[n] else mapa == int(v)) for v, n in selecionadas)
        pasta = self.pasta / "casos" / caso["id"] / "segmentacao" / nome_seguro(etapa["modelo"])
        estruturas, ausentes = {}, []
        for valor, nome, m in mascaras:
            arq = dentro(pasta, f"{nome_seguro(nome)}.nii.gz")
            if not m.any():
                ausentes.append(nome)
                if arq.is_file():
                    import uuid
                    arq.rename(arq.with_suffix("." + uuid.uuid4().hex + ".anterior"))
                continue
            self.gravar(arq, m, ct)
            estruturas[arq.name[:-7]] = dict(nome=nome, valor=int(valor), voxels=int(m.sum()), sha256=sha(arq))
        registro.update(concluida=True, ausentes=ausentes, tarefa=etapa["modelo"], via="lote da The Forge", pos_processamento=any(modos.values()), pos_por_estrutura=modos, estruturas=estruturas, status="rascunho",
                        autoria=dict(desenho=f"{registro['motor']} (modelo de pesos publicados), segmentação automática pelo lote da The Forge",
                                     revisao_medica="pendente"),
                        aviso="Rascunho de IA sujeito a revisão médica.")
        gravar_json(pasta / "ficha.json", registro)

    def etapa_partida_modelo(self, caso, etapa):
        mapa, ct, registro = self.mapa_do_modelo(caso, etapa["modelo"])
        rotulos = [int(r) for r in (etapa["rotulos"] if isinstance(etapa.get("rotulos"), list) else [etapa["rotulo"]])]
        destino = self.pasta / "casos" / caso["id"] / saida_da_etapa(etapa, self.proj)
        self.gravar(destino, np.isin(mapa, rotulos), ct)
        registro.update(arquivo=destino.name, sha256=sha(destino), rotulos_usados=rotulos, status="rascunho",
                        autoria=dict(desenho=f"{registro['motor']} (modelo de pesos publicados), pelo lote da The Forge",
                                     revisao_medica="pendente"),
                        aviso="Rascunho de IA sujeito a revisão médica.")
        gravar_json(destino.parent / (destino.name.replace(".nii.gz", "") + "_ficha.json"), registro)
        self.marcar_partida(caso, destino)

    def etapa_pericardio(self, caso, etapa):
        _ac, pasta_acervo, tc = self.caminhos(caso)
        seg = pasta_acervo / "segmentations"
        if not (seg / "heart.nii.gz").is_file():
            raise FileNotFoundError("O pericárdio corrigido usa o coração e os vizinhos do TotalSegmentator (pasta segmentations).")
        destino = self.pasta / "casos" / caso["id"] / saida_da_etapa(etapa, self.proj)
        self.rodar_script("pericardio_ts.py", "--tc", tc, "--segmentacoes", seg, "--saida", destino.parent)

    def etapa_prv_da(self, caso, etapa):
        _ac, pasta_acervo, tc = self.caminhos(caso)
        guias = self.pasta / "casos" / caso["id"] / "guias"
        destino = self.pasta / "casos" / caso["id"] / saida_da_etapa(etapa, self.proj)
        args = ["--tc", tc, "--camaras", guias / "MOOSE_cardiaco.nii.gz", "--pericardio", guias / "pericardio_corrigido.nii.gz",
                "--saida", destino.parent, "--arquivo", destino.name,
                "--autoria", "da_sulco.py, traçado automático pelo lote da The Forge"]
        apendice = pasta_acervo / "segmentations" / "atrial_appendage_left.nii.gz"
        if apendice.is_file():
            args += ["--apendice", apendice]
        for k in ("margem_mm", "margem_horizontal_mm", "borda_camaras_voxels", "raio_proximal", "raio_medio", "raio_distal"):
            if k in etapa:
                args += ["--" + k.replace("_", "-"), etapa[k]]
        self.rodar_script("da_sulco.py", *args)
        self.marcar_partida(caso, destino)

    def rodar_script(self, nome, *args):
        try:
            r = subprocess.run([sys.executable, "-B", str(APP / nome), *map(str, args)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=str(APP), timeout=SCRIPT_MAX_S,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{nome}: passou de {SCRIPT_MAX_S // 60} minutos nesta TC e foi encerrado.") from None
        if r.returncode != 0:
            raise RuntimeError(f"{nome}: " + (r.stderr or r.stdout).strip().splitlines()[-1][:280])
        print(r.stdout.strip()[-400:], flush=True)

    def marcar_partida(self, caso, destino):
        """O rascunho vira a partida do caso só se ele ainda não tiver uma: não pisa no desenho de ninguém."""
        with trava(self.dados, "projetos"):
            self._marcar_partida(caso, destino)

    def _marcar_partida(self, caso, destino):
        proj = ler_json(self.proj_arq)
        for c in proj["casos"]:
            if c["id"] == caso["id"] and not c.get("partida"):
                c["partida"] = str(destino.relative_to(self.pasta / "casos" / caso["id"])).replace("\\", "/")
                gravar_json(self.proj_arq, proj)
                break


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--projeto", required=True)
    ap.add_argument("--casos", nargs="*")
    ap.add_argument("--segmentar", action="store_true", help="só as segmentações automáticas do projeto")
    ap.add_argument("--threads", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    Lote(ap.parse_args()).rodar()


if __name__ == "__main__":
    main()
