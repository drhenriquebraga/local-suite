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
    """Caixa da TC nos eixos do paciente: x para a esquerda, y para trás, z para a cabeça.

    GUARDA: é aqui, e só aqui, que a série se endireita. De bruços, com os pés primeiro ou inclinada, tudo o que vem
    depois supõe estes eixos, e `transpor` devolve cada máscara à grade da série.
    """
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


def transpor(m, origem, destino, rotulos=False):
    if hasattr(m, "cheia"):
        m = m.cheia()
    if tuple(m.shape) != origem.GetSize()[::-1]:
        raise ValueError("Máscara em grade diferente da TC.")
    a = sitk.GetImageFromArray(np.asarray(m, dtype=np.uint8))
    a.CopyInformation(origem)
    r = sitk.Resample(a, destino, sitk.Transform(), sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8)
    r = sitk.GetArrayFromImage(r)
    return r if rotulos else r.view(bool)


def ler(base, nome):
    if nome not in base:
        raise ValueError("Referência anatômica ausente. " + nome)
    return base.compacta(nome) if hasattr(base, "compacta") else base[nome]


def conferir_posicao(org):
    """Recusa a TC cujo cabeçalho contradiz a anatomia: contorno montado por frente, trás e lado sairia trocado."""
    def meio(k, eixo):
        soma = org[k].sum(tuple(i for i in range(3) if i != eixo), dtype=np.int64)
        return float(np.average(np.arange(len(soma)), weights=soma)) if soma.any() else np.nan

    if (meio("sacrum", 1) < meio("urinary_bladder", 1) or meio("hip_left", 2) < meio("hip_right", 2)
            or any(meio("sacrum", 0) < meio("femur_" + lado, 0) for lado in ("left", "right"))):
        raise ValueError("A anatomia não combina com a posição declarada na série. Confira o decúbito no cabeçalho da TC.")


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
    conferir_posicao(org)
    org["prostate"] = obter("prostate", caixa) if "prostate" in base else np.zeros_like(ct, bool)
    org["spine"] = org["vertebrae_L4"] | org["vertebrae_L5"]
    for k in ("T12", "L1", "L2", "L3", "S1", "S2", "S3", "S4", "S5"):
        n = "vertebrae_" + k
        if n in base:
            org["spine"] |= obter(n, caixa)
    return corpo, ct, caixa, org, centro, bc, lo


def iliacas_inteiras(ref, base, caixa, ct, org, log=None, notas=None):
    """As ilíacas com as falhas da rede completadas: a margem vascular da drenagem não some no vão.

    Vaso inteiro e regular volta como a rede entregou. O psoas volta junto, sem os voxels que tinha tomado do vaso.
    O recorte e a entrada das redes não mudam. notas recebe a observação de cada ilíaca com trecho estimado.
    """
    import radai_vasos
    m = {k: a for k, a in org.items() if a.any()}
    for k in ("aorta", "inferior_vena_cava"):
        if k in base:
            m[k] = transpor(ler(base, k), ref, caixa)
    estimadas = radai_vasos.na_serie(m, MM, ct, log=(lambda t: log("Drenagens pélvicas · " + t)) if log else None)
    if notas is not None:
        notas.update({k: t for k, t in estimadas.items() if k in ILIACAS})
    return {k: m.get(k, org[k]) for k in ILIACAS + ("iliopsoas_left", "iliopsoas_right")}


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
        pred.network = pi.na_placa(pred.network, "musculo", pasta/"fold_all"/"checkpoint_final.pth", depois=pi.otimizar)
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


PROSTATA_PRESENTE_MM3 = 25_000


def reto_da_tc(ref, caixa, base, cb, python, dispositivo, log):
    """O mesmo reto da entrega. Sem ele, o da rede ginecológica do patch."""
    from radai_rectum_jhu import segmentar
    try:
        reto = transpor(segmentar(ref, dispositivo=dispositivo, python_exe=python, log=log,
                                  base_ts=base, auxiliares={})[0], ref, caixa)
        if reto.any():
            return reto
    except (KeyError, RuntimeError, ValueError):
        pass
    return cb == 3


def reto_sem_utero(reto, cb, intestino):
    """O reto sem o pedaço que é útero: a rede do reto foi treinada em pelves masculinas e avança sobre ele.

    Sai o que a rede ginecológica chama de útero e a de órgãos não vê como intestino, com o que isso deixa solto no corte.
    """
    erro = reto & (cb == 1) & ~intestino
    fica = reto & ~erro
    for k in np.flatnonzero(erro.any((1, 2))):
        pecas, n = nd.label(fica[k])
        if n > 1:
            certas = np.bincount(pecas[intestino[k] | (cb[k] == 3)], minlength=n+1) > 0
            certas[0] = False
            if certas.any():
                fica[k] &= certas[pecas]
    return fica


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


MM = (1.5,)*3
ILIACAS = tuple("iliac_%s_%s" % (v, lado) for v in ("artery", "vena") for lado in ("left", "right"))


def repartir(org, choi, cadeias):
    """A união dos linfonodos, cadeia por cadeia. Nenhum voxel entra ou sai."""
    import radai_pelve_cadeias as cd
    return cd.separar(cadeias, org, MM, guia=dict(externa_E=choi == 10, externa_D=choi == 11))


def parede_pelvica(org, musculo, cavidade):
    osso = org["sacrum"] | org["hip_left"] | org["hip_right"] | org["femur_left"] | org["femur_right"]
    return osso | (musculo & ~cavidade)


def montar_reto(ct, org, reto, vizinhos, cavidade, musculo, rot=None, marcos=None, marco_sacral=None):
    """União de reto, mesorreto e mapa das cadeias que entram nela. Sem as cadeias (rot None), vale só o mesorreto."""
    import radai_pelve_reto as pr
    so_mesorreto, bifurcacao = rot is None, None
    if so_mesorreto:
        femur = org["femur_left"] | org["femur_right"]
        cabeca = int(np.flatnonzero(femur.any((1, 2))).max()) + 7

        marco_sacral = int(np.quantile(np.where(org["sacrum"])[0], .25)) + 1
        rot = np.zeros(ct.shape, np.uint8)
    else:
        cabeca = max(p["cabeca"] for p in marcos["lados"].values()) + 7
        bifurcacao = min(p["bifurcacao"] for p in marcos["lados"].values()) - 1
    r = pr.montar(ct, reto, org["colon"], cavidade, vizinhos | org["urinary_bladder"] | org["small_bowel"],
                  parede_pelvica(org, musculo, cavidade), rot, MM, marco_sacral, cabeca, bifurcacao)
    if so_mesorreto:
        return None, r["mesorreto"], None
    return r["uniao"], r["mesorreto"], r["rotulos"]


def montar_loja(ct, org, reto, bulbo, rot, cavidade, musculo):
    """Alvo da próstata operada. Sem as cadeias (rot None), vale só o próprio alvo."""
    import radai_assoalho as assoalho
    import radai_pelve_cadeias as cd
    import radai_pelve_loja as pl
    femur = org["femur_left"] | org["femur_right"]
    parede = parede_pelvica(org, musculo, cavidade)
    cav, _ = assoalho.refinar(ct, cavidade, org["urinary_bladder"] | org["prostate"] | reto, parede, MM,
                              int(np.flatnonzero(femur.any((1, 2))).max()) + 7)
    obturatorias = None if rot is None else np.isin(rot, [cd.NOMES.index("obturatoria_"+l)+1 for l in "DE"])
    return pl.montar(ct, org["urinary_bladder"], reto, org["hip_left"], org["hip_right"], MM, cavidade=cav,
                     parede=parede & ~cav, bulbo=bulbo, prostata=org["prostate"], obturatoria=obturatorias,
                     intestino=org["small_bowel"] | (org["colon"] & ~reto))


def cortado_pela_borda(alvo, ref, caixa):
    """De que lado a TC acaba junto do alvo. A caixa envolve a TC, e numa série inclinada sobra vazio entre as duas.

    A folga é de um corte da série: a rede costuma deixar vazio o primeiro."""
    campo = transpor(np.ones(ref.GetSize()[::-1], bool), ref, caixa)
    n = int(round(ref.GetSpacing()[2] / caixa.GetSpacing()[2])) + 1
    campo = np.pad(campo, ((n, n), (0, 0), (0, 0)))
    return [lado for lado, k in (("inferior", 0), ("superior", 2 * n)) if (alvo & ~campo[k:k + len(alvo)]).any()]


def processar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria=None, motivos=None, notas=None):
    antes = torch.get_num_threads()
    try:
        torch.set_num_threads(min(antes, 4))
        return executar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria, motivos, notas)
    finally:
        torch.set_num_threads(antes)


def executar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria=None, motivos=None, notas=None):
    """memoria guarda as previsões das redes entre pedidos da mesma TC. motivos recebe por que algo não saiu.

    notas recebe, por estrutura entregue, o que conferir nela: a que saiu incompleta e a que se apoia em vaso estimado.
    """
    from radai_output import cruas_da_base
    memoria = {} if memoria is None else memoria
    notas = {} if notas is None else notas
    def etapa(nome):
        if cancelar():
            import engine
            raise engine.Cancelado()
        if log:
            log("Drenagens pélvicas · " + nome)
    def aviso(texto):
        etapa(texto)
        if motivos is not None:
            motivos.append(texto if texto.endswith(".") else texto + ".")
    etapa("Conferindo referências e componentes")
    if not perfil.disponivel():
        raise ValueError(perfil.INDISPONIVEL)
    patch, cav, disc, musc = perfil.pastas()
    base = cruas_da_base(cruas)
    corpo, ct, caixa, org, centro, bc, lo = anatomia(ref, base)
    def guardar(nome, calcular):
        if nome not in memoria:
            etapa(nome)
            memoria[nome] = calcular()
        return memoria[nome]
    def prever(nome):
        return guardar(nome, lambda: pi.predizer(patch, nome, ct.T, centro, org["urinary_bladder"].T).T.copy())
    ch = guardar("Choi", lambda: pi.predizer_choi(patch, corpo, lo[::-1], ct.shape, centro, bc))
    del corpo
    estimadas = memoria.setdefault("Ilíacas completadas", {})
    org.update(guardar("Vasos ilíacos", lambda: iliacas_inteiras(ref, base, caixa, ct, org, log, estimadas)))
    a = prever("DRAW720")
    q = entradas(org, prever("umtv")==2, prever("DRAW722")==1, a, ch)
    dicom = pedido.get("auto")
    cod = pedido.get("perfil") or perfil.escolher_perfil(dicom)
    gland = None
    if cod == "prostata_pelve" or (cod in (None, "reto_pelve") and org["prostate"].any()):
        etapa("Próstata e vesículas")
        try:
            gland = buscar_glandulas(ref, caixa, cruas, org, base, python, dispositivo, log, cancelar)
        except (KeyError, RuntimeError, ValueError):
            aviso("Primário prostático sem confirmação")
    if pedido.get("destinos") and cod == "prostata_pelve" and gland is None:

        aviso("Perfil masculino sem confirmação. Saídas desse perfil omitidas.")
        return {}
    cb = None
    if cod not in ("prostata_pelve", "reto_pelve") or gland is None:
        cb = prever("cervix")
    if not cod:
        uterino = (cb==1) & ~(q["bl"]|q["bow"]|q["bone"]|q["drawRec"]|(cb==3))

        evidencia_m = gland is not None and gland["sv"].any() and gland["jhu"].any() and (
            gland["ts"] & gland["cad"]).sum() >= .5 * min(gland["cad"].sum(), gland["ts"].sum())
        evidencia_f = (not org["prostate"].any() and uterino.sum() >= 300 and
                       uterino.sum() >= .75*(cb==1).sum() and (uterino & q["rawU"]).any())
        cod = perfil.escolher_perfil(dicom, prostata_confirmada=evidencia_m,
                                      anatomia_ginecologica_confirmada=evidencia_f)
    if cod in perfil.ALVO_MONTADO:
        reto = gland["rectRaw"] if gland is not None else reto_da_tc(ref, caixa, base, cb, python, dispositivo, log)
    if cod == "loja_prostatica" and org["prostate"].sum() * np.prod(MM) > PROSTATA_PRESENTE_MM3:
        etapa("Há próstata visível nesta TC. Confira se o protocolo é o de próstata operada.")
    feminino, no_utero = cod not in ("prostata_pelve", "reto_pelve") or gland is None, ""
    if feminino:
        if cod == "prostata_pelve":
            cod = None
        ut = cb==1
        livre = ut & ~(q["bl"]|q["bow"]|q["bone"]|q["drawRec"]|(cb==3))
        sem_utero = not cod or cod == "loja_prostatica" or (cod == "reto_pelve" and org["prostate"].any())
        if sem_utero or livre.sum() < max(300, .5*ut.sum()) or not (livre & q["rawU"]).any():
            ut.fill(False)
        elif cod == "reto_pelve":
            inteiro, reto = reto, reto_sem_utero(reto, cb, org["colon"])
            sobra_ml = (inteiro & ~reto).sum() * np.prod(MM) / 1000
            if sobra_ml >= .05:
                no_utero = perfil.RETO_NO_UTERO % ("%.1f" % sobra_ml).replace(".", ",")
                etapa(no_utero)
        q.update(utCB=ut, rectRaw=cb==3, cbBl=cb==4)
    else:
        q.update(gland, bulb=a==6)
    cavidade = guardar("Cavidade abdominal", lambda: limite(cav, ct, org["spine"]))
    discos = guardar("Discos intervertebrais", lambda: limite(disc, ct, org["spine"], True))
    musculo, fim = guardar("Musculatura", lambda: muscular(musc, ct, q["fem"]))
    etapa("Compondo contornos para revisão")
    rot = None
    try:
        uniao, cadeias, alvo = compor19(q, ct, org, feminino, musculo.copy(), fim, cavidade.copy(), discos.copy())
    except (ValueError, AssertionError) as recusa:
        # GUARDA: a composição também recusa a anatomia por assert; o alvo montado não depende dela.
        if cod not in perfil.ALVO_MONTADO:
            raise recusa if isinstance(recusa, ValueError) else ValueError(perfil.SEM_COMPOSICAO) from recusa
        aviso("Drenagens sem confirmação. Segue só " + ("a loja prostática." if cod == "loja_prostatica" else "o mesorreto."))
        uniao = cadeias = alvo = None
    if cadeias is not None:
        try:
            rot, marcos = repartir(org, ch, cadeias)
        except ValueError:
            if cod == "reto_pelve":
                cadeias = None
                aviso("Cadeias sem separação confiável. Segue só o mesorreto.")
            else:
                aviso("Cadeias sem separação confiável. Segue a união dos linfonodos.")
    cortes, recusado = [], ""
    try:
        if cod == "reto_pelve":
            if alvo is None:
                alvo = q["utCB"] | (cb == 2) if feminino else q["pr"] | q["sv"]
            vizinhos = alvo | org["prostate"]
            uniao, alvo, rot = (montar_reto(ct, org, reto, vizinhos, cavidade, musculo) if cadeias is None else
                                montar_reto(ct, org, reto, vizinhos, cavidade, musculo, rot, marcos, q["marco_sacral"]))
        elif cod == "loja_prostatica":
            alvo, limites = montar_loja(ct, org, reto, a == 6, rot, cavidade, musculo)
            uniao, cortes = alvo if cadeias is None else alvo | cadeias, limites["cortado"]
    except ValueError as recusa:
        # GUARDA: sem o mesorreto ou a loja, as cadeias já separadas continuam válidas.
        if cadeias is None:
            raise
        uniao, alvo, recusado = None, np.zeros_like(cadeias), " " + str(recusa)
    def original(a, rotulos=False):
        return transpor(a, caixa, ref, rotulos)
    prim = original(alvo) if cod and alvo.any() else None
    if cod in perfil.ALVO_MONTADO:
        na_borda = cortado_pela_borda(alvo, ref, caixa) if prim is not None else ()
        cortes = [lado for lado in ("inferior", "superior") if lado in cortes or lado in na_borda]
        if prim is None:
            aviso(("A loja prostática" if cod == "loja_prostatica" else "O mesorreto") + " não se formou nesta TC." + recusado)
        elif cortes:
            texto = perfil.INCOMPLETA + " e do ".join(cortes) + "."
            aviso(perfil.PERFIS[cod][4] + ". " + texto)
            notas.update({nome: texto for nome in (perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod])})
        if no_utero and prim is not None:
            for nome in (perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod]):
                notas[nome] = " ".join(filter(None, (notas.get(nome), no_utero)))
    saida = perfil.estruturas(cod, avulsa=pedido.get("avulsa",False),
                              primario_confiavel=prim is not None, primario=prim,
                              cadeias=None if cadeias is None else original(cadeias),
                              uniao=original(uniao) if cod and uniao is not None else None,
                              separadas=None if rot is None else original(rot, True))
    for nome in perfil.ao_redor_dos_vasos(saida, estimadas):
        notas[nome] = " ".join(filter(None, (notas.get(nome), perfil.VASO_ESTIMADO)))
    return saida
