# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import test_nomes_proprios as TN
import _cleanup

_cleanup.adotar_prefixo("radai_t_nomes_")

import numpy as np
import pydicom
import engine as E
import radai_config as RC
import radai_derivadas as D
import radai_geom
import radai_output as RO
import radai_sets as RS

checar, secao = TN.checar, TN.secao

LINHAS = [{"nome_padrao": n, "task": "total_v3"} for n in
          ("Heart_ai", "Lung_L_ai", "Lung_R_ai", "Esophagus_ai", "Trachea_ai")]


def teste_a_geometria():
    secao(u"radai_derivadas.mascara: expansão, contração e anel")
    g = radai_geom.Grade((1.0, 1.0, 1.0))
    base = np.zeros((40, 40, 40), bool)
    base[15:25, 15:25, 15:25] = True
    mais = D.mascara(base, {"forma": "solida", "mm": 5.0}, g)
    menos = D.mascara(base, {"forma": "solida", "mm": -2.0}, g)
    anel = D.mascara(base, {"forma": "anel", "de_mm": 0.0, "ate_mm": 5.0}, g)
    interno = D.mascara(base, {"forma": "anel", "de_mm": -3.0, "ate_mm": 0.0}, g)
    checar(u"+5 mm contém a origem e passa 4 voxels de cada face",
           (mais & base).sum() == base.sum() and mais[20, 20, 10:30].sum() == 20 and mais[20, 20, 9] == False,
           int(mais[20, 20].sum()))
    checar(u"-2 mm fica dentro da origem, com 2 voxels a menos por face",
           not (menos & ~base).any() and menos[20, 20, 17:23].all() and not menos[20, 20, 16])
    checar(u"o anel de 0 a 5 mm não toca a origem e cabe na expansão",
           anel.any() and not (anel & base).any() and not (anel & ~mais).any()
           and anel.sum() == mais.sum() - base.sum())
    checar(u"  ISCA: o anel sem o desconto da distância interna seria a expansão inteira",
           (mais & base).any() and (mais.sum() != anel.sum()))
    checar(u"o anel de -3 a 0 mm é a casca interna da origem",
           interno.any() and not (interno & ~base).any() and not interno[20, 20, 20])
    corpo = np.zeros_like(base)
    corpo[:, :, :22] = True
    cortada = D.mascara(base, {"forma": "solida", "mm": 5.0}, g, corpo)
    checar(u"o contorno do paciente limita a derivada", not (cortada & ~corpo).any()
           and cortada.sum() < mais.sum())
    checar(u"a medida vai ao passo de 0,5 mm", D.limpar({"forma": "solida", "mm": "3.26"})["mm"] == 3.5)
    checar(u"rótulo curto e descrição sem acento para o DICOM",
           D.rotulo_curto({"forma": "anel", "de_mm": 0, "ate_mm": 10}) == u"+0 → +10 mm"
           and all(ord(c) < 128 for c in D.descricao({"forma": "solida", "mm": -3}, ["Heart_ai"], True)))


def teste_a_conferencia():
    secao(u"radai_config.conferir_protocolo: vazias e expansões")
    bruto = {"nome": "T", "modalidade": "CT", "estruturas": ["Heart_ai", "Lung_L_ai", "Lung_R_ai"],
             "merges": [{"nome": "Pulmoes", "de": ["Lung_L_ai", "Lung_R_ai"]}],
             "vazias": ["PTV_boost", "BODY", "Pulmoes", ""],
             "derivadas": [{"nome": "Heart_5", "origem": "Heart_ai", "forma": "solida", "mm": 5},
                           {"nome": "Anel_P", "origem": "pulmoes", "forma": "anel", "de_mm": 0, "ate_mm": 10},
                           {"nome": "Fora", "origem": "Trachea_ai", "forma": "solida", "mm": 3},
                           {"nome": "Zero", "origem": "Heart_ai", "forma": "solida", "mm": 0},
                           {"nome": "Fino", "origem": "Heart_ai", "forma": "anel", "de_mm": 2, "ate_mm": 2.5},
                           {"nome": "PTV_x", "origem": "Heart_ai", "forma": "solida", "mm": 2}]}
    p, e = RC.conferir_protocolo(bruto, LINHAS, achados=())
    checar(u"a vazia aceita nome de alvo (o contorno é desenhado no TPS)", "vazia:0" not in e, e.get("vazia:0"))
    checar(u"  e recusa o contorno externo, o nome repetido e o vazio",
           e.get("vazia:1") == RC.MOTIVO_RESERVADO and e.get("vazia:2") == RC.MOTIVO_UNIAO_REPETIDA
           and e.get("vazia:3") == RC.MOTIVO_SEM_NOME_VAZIA, e)
    checar(u"a derivada da união acha a união sem distinguir caixa",
           "derivada:1" not in e and p["derivadas"][1]["origem"] == "Pulmoes")
    checar(u"a origem fora do protocolo, a margem zero e o anel fino são recusados",
           e.get("derivada:2") == D.MOTIVO_ORIGEM_FORA and e.get("derivada:3") == D.MOTIVO_MM
           and e.get("derivada:4") == D.MOTIVO_ANEL, e)
    checar(u"a derivada, que leva contorno da IA, continua sem nome de alvo",
           e.get("derivada:5") == RC.MOTIVO_RESERVADO, e.get("derivada:5"))
    checar(u"os nomes criados reservam o lugar contra as tags próprias",
           {"pulmoes", "heart_5", "anel_p", "ptv_boost"} <= RC.unioes_por_modalidade([p]).get("CT", set()))
    vazio, _e = RC.conferir_protocolo({"nome": "S", "modalidade": "CT", "estruturas": ["Heart_ai"]}, LINHAS, achados=())
    checar(u"o protocolo sem vazias nem derivadas não ganha chaves novas",
           "vazias" not in vazio and "derivadas" not in vazio)


def _protocolo():
    p = TN._protocolo()
    p["merges"] = [p["merges"][0]]
    p["derivadas"] = [{"nome": "Heart_5", "origem": "Heart_ai", "forma": "solida", "mm": 5},
                      {"nome": "Anel_P", "origem": "Pulmoes", "forma": "anel", "de_mm": 0, "ate_mm": 10}]
    p["vazias"] = ["PTV_boost", "Bolus"]
    return p


def teste_a_selecao():
    secao(u"radai_sets.selecao_do_protocolo leva as derivadas e as vazias")
    sel = RS.selecao_do_protocolo(_protocolo())
    por_nome = dict((u["nome"], u) for u in sel["unioes"])
    checar(u"a derivada do coração usa a chave do coração",
           por_nome.get("Heart_5", {}).get("de") == ["heart"], por_nome.get("Heart_5"))
    checar(u"a derivada da união herda os membros da união",
           sorted(por_nome.get("Anel_P", {}).get("de") or ()) == sorted(por_nome["Pulmoes"]["de"]))
    checar(u"as vazias entram sem membros, marcadas",
           por_nome.get("PTV_boost") == {"nome": "PTV_boost", "de": [], "vazia": True}
           and por_nome.get("Bolus", {}).get("vazia") is True)


def teste_a_entrega():
    secao(u"o STUDY do protocolo grava a expansão, o anel e as vazias")
    base = tempfile.mkdtemp(prefix="radai_t_nomes_")
    try:
        serie = TN._serie(base)
        p = _protocolo()
        with TN.Duble(nomes={"Heart_ai": "Coracao"}, protocolos=[p]):
            r, linhas = TN._rodar(base, serie, modo="perso", protocolo=p)
        ds, num, desc, alg, ger, cont = TN._rois(r["oar"])
        checar(u"o STUDY tem a expansão, o anel, as vazias e a união",
               {"Heart_5", "Anel_P", "PTV_boost", "Bolus", "Pulmoes", "Coracao"} <= set(num), sorted(num))
        checar(u"a expansão de 5 mm ocupa mais cortes que o coração",
               cont.get(num.get("Heart_5"), 0) > cont.get(num.get("Coracao"), 0) > 0,
               (cont.get(num.get("Heart_5")), cont.get(num.get("Coracao"))))
        checar(u"o anel tem contorno", cont.get(num.get("Anel_P"), 0) > 0)
        checar(u"a descrição diz a origem, a medida e a sugestão não aprovada",
               desc.get("Heart_5", "").startswith("Expansao de 5 mm de Heart_ai")
               and desc.get("Heart_5", "").endswith("Sugestao nao aprovada.")
               and "Anel de +0 a +10 mm" in desc.get("Anel_P", ""), (desc.get("Heart_5"), desc.get("Anel_P")))
        checar(u"  com a procedência da derivada do protocolo",
               ger.get("Heart_5") == "Radioterapia.AI (expansao/anel, protocolo proprio)")
        checar(u"as vazias saem sem contorno, MANUAL, com a descrição da vazia",
               all(cont.get(num.get(n), 0) == 0 and alg.get(n) == "MANUAL"
                   and desc.get(n) == E.DESCRICAO_DA_VAZIA for n in ("PTV_boost", "Bolus")),
               [(n, cont.get(num.get(n)), alg.get(n)) for n in ("PTV_boost", "Bolus")])
        checar(u"a numeração das ROIs continua única", len(set(num.values())) == len(num))
        checar(u"a entrega não sai parcial nem acusa as vazias como faltantes",
               r.get("parcial") is None and not {"PTV_boost", "Bolus", "Heart_5", "Anel_P"}
               & set(r.get("rois_sem_contorno") or ()), (r.get("parcial"), r.get("rois_sem_contorno")))
        rt = r["oar"]
        copia = os.path.join(base, "isca.dcm")
        shutil.copy(rt, copia)
        sd = RO.Saida(E, serie, os.path.join(base, "isca"), "RS_RadAI_20261025_1a2b3c4d.dcm",
                      tasks=["total_v3"], versao="bateria", log=lambda m: None, modalidade="CT")
        os.makedirs(os.path.join(base, "isca"), exist_ok=True)
        propostas = dict((n, n) for n in num)
        gravadas = sd._publicar_entrega(copia, os.path.join(base, "isca", "a.dcm"),
                                        dict(propostas, **{"vazia:PTV_boost": "PTV_boost"}))
        fica = pydicom.dcmread(os.path.join(base, "isca", "a.dcm"))
        nomes = [str(x.ROIName) for x in fica.StructureSetROISequence]
        checar(u"  ISCA: sem a marca de vazia pedida, a publicação tira a ROI sem contorno",
               "PTV_boost" in nomes and "Bolus" not in nomes and "vazia:PTV_boost" in gravadas, nomes)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    print(u"test_protocolo_derivadas | protocolo próprio: estruturas vazias, expansões e anéis")
    for t in (teste_a_geometria, teste_a_conferencia, teste_a_selecao, teste_a_entrega):
        try:
            t()
        except Exception as e:
            import traceback
            checar(u"%s (excecao inesperada)" % t.__name__, False, u"%s: %s" % (type(e).__name__, e))
            traceback.print_exc()
    falhas = [(n, d) for n, ok, d in TN._RES if not ok]
    print(u"\n" + u"=" * 64)
    if falhas:
        print(u"FALHOU: %d de %d checagens" % (len(falhas), len(TN._RES)))
        for n, d in falhas:
            print(u"  - %s%s" % (n, (u"  [%s]" % d) if d else u""))
    else:
        print(u"OK: %d checagens, todas passaram" % len(TN._RES))
    print(u"=" * 64)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
