"""Execução serial da tarefa pélvica. Sem rede e sem persistir recortes."""
import itertools
import numpy as np
from scipy import ndimage as nd
import SimpleITK as sitk
import torch

import radai_pelve as perfil
import radai_pelve_inferir as pi
from radai_pelve_compor import compor19


def grade(ref):
    if ref.GetDimension() != 3 or ref.GetNumberOfComponentsPerPixel() != 1:
        raise ValueError("É necessária uma TC tridimensional.")
    cantos = np.array([ref.TransformIndexToPhysicalPoint(p)
                       for p in itertools.product(*[(0, n-1) for n in ref.GetSize()])])
    inicio = cantos.min(0)
    tamanho = np.ceil((cantos.max(0) - inicio) / 1.5).astype(int) + 1
    if (tamanho < 1).any() or tamanho.prod() > 160_000_000:
        raise ValueError("Campo incompatível com a tarefa pélvica.")
    img = sitk.Image(tamanho.tolist(), sitk.sitkUInt8)
    img.SetOrigin(inicio.tolist())
    img.SetSpacing((1.5,)*3)
    return img


def transpor(m, origem, destino):
    if hasattr(m, "cheia"):
        m = m.cheia()
    if tuple(m.shape) != origem.GetSize()[::-1]:
        raise ValueError("Máscara em grade diferente da TC.")
    a = sitk.GetImageFromArray(np.asarray(m, dtype=np.uint8))
    a.CopyInformation(origem)
    r = sitk.Resample(a, destino, sitk.Transform(), sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8)
    return sitk.GetArrayFromImage(r).view(bool)


def ler(base, nome):
    if nome not in base:
        raise ValueError("Referência anatômica ausente. " + nome)
    return base.compacta(nome) if hasattr(base, "compacta") else base[nome]


def anatomia(ref, base):
    inteira = grade(ref)
    def obter(k, destino):
        return transpor(ler(base, k), ref, destino)
    art = obter("iliac_artery_left", inteira) | obter("iliac_artery_right", inteira)
    bl = obter("urinary_bladder", inteira)
    fatias, centro, bc, lo = pi.recorte(art.T, bl.T)
    del art, bl
    caixa = inteira[fatias]
    if min(caixa.GetSize()) < 128:
        raise ValueError("Campo pélvico insuficiente.")
    volume = sitk.Resample(ref, inteira, sitk.Transform(), sitk.sitkLinear, -1024, sitk.sitkInt16)
    corpo = sitk.GetArrayFromImage(volume)
    ct = np.ascontiguousarray(corpo[fatias[::-1]])
    chaves = ["sacrum", "urinary_bladder", "small_bowel", "colon", "duodenum",
              "vertebrae_L4", "vertebrae_L5"]
    chaves.extend(k+"_"+lado for k in ("hip", "femur", "iliac_artery", "iliac_vena", "iliopsoas")
                  for lado in ("left", "right"))
    org = {}
    for k in chaves:
        nome = "small_intestine" if k == "small_bowel" and k not in base else k

        if nome not in base and k in ("duodenum", "vertebrae_L4"):
            org[k] = np.zeros_like(ct, bool)
        else:
            org[k] = obter(nome, caixa)
    org["prostate"] = obter("prostate", caixa) if "prostate" in base else np.zeros_like(ct, bool)
    org["spine"] = org["vertebrae_L4"] | org["vertebrae_L5"]
    for k in ("T12", "L1", "L2", "L3", "S1", "S2", "S3", "S4", "S5"):
        n = "vertebrae_" + k
        if n in base:
            org["spine"] |= obter(n, caixa)
    return corpo, ct, caixa, org, centro, bc, lo


@torch.inference_mode()
def limite(pasta, ct, coluna, disco=False):
    model, cfg, stats, labs = pi.modelo("TS", pasta, auxiliar=True)
    nome, classe = ("intervertebral_discs", 2) if disco else ("abdominal_cavity", 1)
    if (labs.get(nome) != classe or cfg["patch_size"] != [128]*3 or
            not np.allclose(cfg["spacing"], [1.5]*3)):
        raise ValueError("Modelo auxiliar incompatível. " + nome)
    img = np.ascontiguousarray(ct[:, ::-1, ::-1], dtype="f4")
    img = np.clip(img, stats["percentile_00_5"], stats["percentile_99_5"])
    img = (img-stats["mean"])/stats["std"]
    h = 128
    w = np.exp(-sum(((x-(h-1)/2)/(h/8))**2 for x in np.ogrid[:h, :h, :h])/2).astype("f")
    acc = np.zeros((len(labs), *img.shape), "f")
    blocos = itertools.product(*(np.linspace(0, n-h, 2 if n>h else 1).round().astype(int)
                                for n in img.shape))
    if disco:
        idx = np.asarray(np.where(coluna[:, ::-1, ::-1]))
        if not idx.size:
            raise ValueError("Coluna fora do campo.")
        meio = np.median(idx, axis=1).round().astype(int)
        meio[0] = img.shape[0]-h//2
        blocos = [tuple(np.clip(meio-h//2, 0, np.array(img.shape)-h))]
    for inicio in blocos:
        sl = tuple(slice(i, i+h) for i in inicio)
        x = torch.from_numpy(np.ascontiguousarray(img[sl]))[None,None]
        y = model(x.contiguous(memory_format=torch.channels_last_3d))[0]
        if not torch.isfinite(y).all():
            raise ValueError("Saída não finita no modelo auxiliar.")
        acc[(slice(None),)+sl] += y.numpy()*w
    return np.ascontiguousarray(acc.argmax(0)[:, ::-1, ::-1] == classe)


def muscular(pasta, ct, fem):
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    pred = nnUNetPredictor(tile_step_size=.5, use_gaussian=True, use_mirroring=False,
                          device=torch.device("cpu"), perform_everything_on_device=False,
                          verbose=False, verbose_preprocessing=False, allow_tqdm=False)
    pred.initialize_from_trained_model_folder(str(pasta), use_folds=("all",), checkpoint_name="checkpoint_final.pth")
    cfg = pred.configuration_manager
    if not np.allclose(cfg.spacing, [1.5]*3) or int(pred.dataset_json["labels"]["skeletal_muscle"]) != 1:
        raise ValueError("Modelo muscular incompatível.")
    pre = cfg.preprocessor_class(verbose=False)
    fim = min(len(ct), max(32, int(np.flatnonzero(fem.any((1,2)))[-1])+13))
    data = np.ascontiguousarray(ct[None,:fim], dtype="f")
    x, _, props = pre.run_case_npy(data, None, {"spacing":[1.5]*3}, pred.plans_manager, cfg, pred.dataset_json)
    if tuple(pred.plans_manager.transpose_forward) != (0,1,2):
        raise ValueError("Ordem de eixos inválida.")
    caixa = tuple(slice(*q) for q in props["bbox_used_for_cropping"])
    mask = np.zeros_like(ct, bool)
    with torch.inference_mode():
        pred.network.eval()
        pi.otimizar(pred.network)
        logits = pred.predict_logits_from_preprocessed_data(torch.from_numpy(x).contiguous())
        mask[caixa] = logits.argmax(0).cpu().numpy() == 1
    if not mask.any():
        raise ValueError("Referência muscular ausente.")
    return mask, fim


def glandulas(org, cad, ves, jhu, reto):
    import engine
    import radai_geom as geo
    import radai_vesiculas as vs
    C = engine.MascaraCompacta.de
    grid = geo.Grade((1.5,)*3)
    def suave(a, nome):
        if not a.any():
            return a.copy()
        mm = engine.suavizacao_de(nome, 1., esforco="maximo")
        if nome == "seminal_vesicles":
            s = engine._suavizar_vesiculas(C(a), mm, grid)
        else:
            s = geo.suavizar(C(a), mm, grid, compactar=engine.MascaraCompacta,
                             parar_se_fina_mm=engine.ESPESSURA_FINA_MM)
        return a.copy() if isinstance(s, geo.Fina) or not s.any() else s.cheia()
    ts = org["prostate"]
    if not (ts & cad).any() or not ves.any() or not reto.any():
        raise ValueError("Primário sem confirmação entre as fontes.")
    labels, _ = nd.label(suave(ts | cad, "prostate"), np.ones((3,3,3), bool))
    pr = labels == np.argmax(np.bincount(labels.ravel())[1:])+1
    base = suave(ves, "seminal_vesicles")
    sv = base
    if jhu.any() and base.any():
        matriz = np.diag([-1.5, -1.5, 1.5])[:, ::-1]
        sv = vs.complementar(C(pr), C(base), C(jhu), matriz)[0].cheia()
    return dict(pr=pr, sv=sv & ~pr, ts=ts, cad=cad, cadSV=base, jhu=jhu, rectRaw=reto)


def buscar_glandulas(ref, caixa, cruas, org, base, python, dispositivo, log, cancelar):
    from radai_rectum_jhu import segmentar
    from radai_v9_motores import contornar
    tarefa = "cads_556_prostate"
    cad = cruas.get(tarefa) or {}
    if not all(k in cad for k in ("prostate", "seminal_vesicle")):
        cad = contornar(tarefa, ref, cruas, avulsa=True, dispositivo=dispositivo,
                        python_exe=python, log=log, cancelado=cancelar)
    aux = {}
    reto, _ = segmentar(ref, dispositivo=dispositivo, python_exe=python, log=log,
                        base_ts=base, auxiliares=aux)
    def local(a):
        return transpor(a, ref, caixa)
    jhu = (local(aux["vesiculas_jhu"]) if "vesiculas_jhu" in aux else
           np.zeros_like(org["prostate"]))
    return glandulas(org, local(ler(cad, "prostate")), local(ler(cad, "seminal_vesicle")), jhu, local(reto))


def entradas(org, u, w, a, ch):
    def par(n):
        return org[n+"_left"] | org[n+"_right"]
    hip, fem, sac = par("hip"), par("femur"), org["sacrum"]
    head = (a==4) | (a==5)
    q = dict(bone=hip|fem|sac|org["spine"]|head, hip=hip, sac=sac, fem=fem, head=head,
             ps=par("iliopsoas"), bl=org["urinary_bladder"], art=par("iliac_artery"),
             vein=par("iliac_vena"), small=org["small_bowel"], colon=org["colon"],
             duo=org["duodenum"], rawU=u, rawDraw=w, umtvOrig=u, bag=a==3,
             drawBl=a==1, drawRec=a==2, choi=(ch>=8)&(ch<=16), ing=(ch==17)|(ch==18))
    q.update({"choi"+str(i):ch==i for i in range(8,17)})
    q["bow"] = q["small"] | q["colon"] | q["duo"]
    return q


def processar(ref, cruas, pedido, python, dispositivo, log, cancelar):
    antes = torch.get_num_threads()
    try:
        torch.set_num_threads(min(antes, 4))
        return executar(ref, cruas, pedido, python, dispositivo, log, cancelar)
    finally:
        torch.set_num_threads(antes)


def executar(ref, cruas, pedido, python, dispositivo, log, cancelar):
    from radai_output import cruas_da_base
    def etapa(nome):
        if cancelar():
            import engine
            raise engine.Cancelado()
        if log:
            log("Drenagens pélvicas · " + nome)
    etapa("Conferindo referências e componentes")
    if not perfil.disponivel():
        raise ValueError(perfil.INDISPONIVEL)
    patch, cav, disc, musc = perfil.pastas()
    base = cruas_da_base(cruas)
    corpo, ct, caixa, org, centro, bc, lo = anatomia(ref, base)
    def prever(nome):
        etapa(nome)
        return pi.predizer(patch, nome, ct.T, centro, org["urinary_bladder"].T).T.copy()
    etapa("Choi")
    ch = pi.predizer_choi(patch, corpo, lo[::-1], ct.shape, centro, bc)
    del corpo
    a = prever("DRAW720")
    q = entradas(org, prever("umtv")==2, prever("DRAW722")==1, a, ch)
    dicom = pedido.get("auto")
    cod = pedido.get("perfil") or perfil.escolher_perfil(dicom)
    gland = None
    if cod == "prostata_pelve" or (not cod and org["prostate"].any()):
        etapa("Próstata e vesículas")
        try:
            gland = buscar_glandulas(ref, caixa, cruas, org, base, python, dispositivo, log, cancelar)
        except (KeyError, RuntimeError, ValueError):
            etapa("Primário prostático sem confirmação")
    if pedido.get("destinos") and cod == "prostata_pelve" and gland is None:

        etapa("Perfil masculino sem confirmação. Saídas desse perfil omitidas.")
        return {}
    cb = None
    if cod != "prostata_pelve" or gland is None:
        cb = prever("cervix")
    if not cod:
        uterino = (cb==1) & ~(q["bl"]|q["bow"]|q["bone"]|q["drawRec"]|(cb==3))

        evidencia_m = gland is not None and gland["sv"].any() and gland["jhu"].any() and (
            gland["ts"] & gland["cad"]).sum() >= .5 * min(gland["cad"].sum(), gland["ts"].sum())
        evidencia_f = (not org["prostate"].any() and uterino.sum() >= 300 and
                       uterino.sum() >= .75*(cb==1).sum() and (uterino & q["rawU"]).any())
        cod = perfil.escolher_perfil(dicom, prostata_confirmada=evidencia_m,
                                      anatomia_ginecologica_confirmada=evidencia_f)
    feminino = cod != "prostata_pelve" or gland is None
    if feminino:
        if cod == "prostata_pelve":
            cod = None
        ut = cb==1
        livre = ut & ~(q["bl"]|q["bow"]|q["bone"]|q["drawRec"]|(cb==3))
        if not cod or livre.sum() < max(300, .5*ut.sum()) or not (livre & q["rawU"]).any():
            ut.fill(False)
        q.update(utCB=ut, rectRaw=cb==3, cbBl=cb==4)
    else:
        q.update(gland, bulb=a==6)
    etapa("Cavidade abdominal")
    cavidade = limite(cav, ct, org["spine"])
    etapa("Discos intervertebrais")
    discos = limite(disc, ct, org["spine"], True)
    etapa("Musculatura")
    musculo, fim = muscular(musc, ct, q["fem"])
    etapa("Compondo contornos para revisão")
    uniao, cadeias, alvo = compor19(q, ct, org, feminino, musculo, fim, cavidade, discos)
    def original(a):
        return transpor(a, caixa, ref)
    prim = original(alvo) if cod and alvo.any() else None
    return perfil.estruturas(cod, avulsa=pedido.get("avulsa",False),
                             primario_confiavel=prim is not None, primario=prim,
                             cadeias=original(cadeias), uniao=original(uniao) if cod else None)
