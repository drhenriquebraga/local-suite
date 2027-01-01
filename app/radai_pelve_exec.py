"""Execução serial da tarefa pélvica. Sem rede e sem persistir recortes."""
import itertools
import os
import traceback

import numpy as np
from scipy import ndimage as nd
import SimpleITK as sitk
import torch

import radai_pelve as perfil
import radai_pelve_inferir as pi
from radai_pelve_compor import compor19, nivel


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
            osso = obter(n, caixa)
            org["spine"] |= osso
            if k == "S1":
                org["vertebrae_S1"] = osso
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
            s = engine._suavizar_por_peca(C(a), mm, grid)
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


def reto_conferido(ref, base, python, dispositivo, log, cortar, aux):
    """O reto da rede na grade da TC, com a mesma conferência da entrega."""
    import radai_geom
    import radai_reto_limite
    from radai_rectum_jhu import segmentar
    reto = segmentar(ref, dispositivo=dispositivo, python_exe=python, log=log, base_ts=base, auxiliares=aux)[0]
    def orgao(k):
        return ler(base, k) if k in base else None
    grade = radai_geom.Grade.de_sitk(ref)
    return radai_reto_limite.liso(radai_reto_limite.conferir(reto, orgao, grade, cortar)[0], orgao, grade)


def buscar_glandulas(ref, caixa, cruas, org, base, python, dispositivo, log, cancelar, cortar=True):
    from radai_v9_motores import contornar
    tarefa = "cads_556_prostate"
    cad = cruas.get(tarefa) or {}
    if not all(k in cad for k in ("prostate", "seminal_vesicle")):
        cad = contornar(tarefa, ref, cruas, avulsa=True, dispositivo=dispositivo,
                        python_exe=python, log=log, cancelado=cancelar)
    aux = {}
    reto = reto_conferido(ref, base, python, dispositivo, log, cortar, aux)
    def local(a):
        return transpor(a, ref, caixa)
    jhu = (local(aux["vesiculas_jhu"]) if "vesiculas_jhu" in aux else
           np.zeros_like(org["prostate"]))
    return glandulas(org, local(ler(cad, "prostate")), local(ler(cad, "seminal_vesicle")), jhu, local(reto))


PROSTATA_PRESENTE_MM3 = 25_000
RETO_NO_UTERO = "Reto no útero"


def reto_da_tc(ref, caixa, base, cb, python, dispositivo, log, cortar=True, aviso=None):
    """O mesmo reto da entrega. Sem ele, o da rede ginecológica do patch, que para um pouco antes do canal anal."""
    import radai_geom
    import radai_reto_limite as limite
    try:
        reto = transpor(reto_conferido(ref, base, python, dispositivo, log, cortar, {}), ref, caixa)
        if reto.any():
            return reto
    except (KeyError, RuntimeError, ValueError):
        pass
    reto = cb == 3
    if reto.any() and "sacrum" in base and limite.acaba_alto(reto, transpor(ler(base, "sacrum"), ref, caixa), radai_geom.Grade(MM),
                                                             -limite.ALEM_DO_SACRO_MM):
        reto = np.zeros_like(reto)
    if reto.any() and aviso:
        aviso(perfil.RETO_DE_RESERVA)
    return reto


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
CABECAS_MM = 10.0
ILIACAS = tuple("iliac_%s_%s" % (v, lado) for v in ("artery", "vena") for lado in ("left", "right"))


def cabecas_juntas(org):
    """Os fêmures com o topo na mesma altura, a do mais baixo: as duas ilíacas externas acabam no mesmo corte.

    Topos a mais de CABECAS_MM um do outro são quadril que subiu ou prótese, e cada lado fica com o seu.
    """
    topo = {k: nivel(org[k]) for k in ("femur_left", "femur_right")}
    alto, fim = max(topo, key=topo.get), min(topo.values())
    if not fim or not 0 < (topo[alto] - fim) * MM[0] <= CABECAS_MM:
        return org
    femur = org[alto].copy()
    femur[fim:] = False
    return {**org, alto: femur}


def repartir(org, choi, cadeias, falta):
    """A união dos linfonodos, cadeia por cadeia, e o que faltava a ela. Nenhum voxel entra ou sai."""
    import radai_pelve_cadeias as cd
    rot, marcos = cd.separar(cadeias, org, MM, guia=dict(externa_E=choi == 10, externa_D=choi == 11))
    seguir_a_cadeia(rot, falta)
    return rot, marcos


CADEIAS_DO_CHOI = {8: "comum_E", 9: "comum_D", 10: "externa_E", 11: "externa_D", 12: "interna_E", 13: "interna_D",
                   14: "obturatoria_E", 15: "obturatoria_D", 16: "presacral"}
RESERVA_MIN_MM3 = 5000
METAL_HU, METAL_MIN_MM3 = 2500, 500
PELVE_INCLINADA_GRAUS = 5


def marco_do_sacro(sacro):
    """S2/S3 sem o cruzamento das cadeias: onde sobra um quarto do sacro para baixo."""
    return int(np.quantile(np.where(sacro)[0], .25)) + 1


def nos_da_rede(ct, org, q, choi, cavidade, resto):
    """A reserva das drenagens: o que a rede marcou e os 7 mm das ilíacas no trecho dela. None quando a rede não achou cadeias.

    GUARDA: o vaso liga os cortes que o metal apagou da rede, mas não passa do último corte dela nem do topo da cabeça do fêmur.
    """
    import radai_pelve_margem as margem
    da_rede = (choi >= 8) & (choi <= 16)
    if da_rede.sum() * np.prod(MM) < RESERVA_MIN_MM3 or not org["sacrum"].any():
        return None
    fora = fora_da_drenagem(org, q, None, resto) | ~cavidade
    zs = np.flatnonzero((da_rede & ~fora).any((1, 2)))
    if not len(zs):
        return None
    nos = da_rede & ~fora
    for lado in ("left", "right"):
        vaso = org["iliac_artery_" + lado] | org["iliac_vena_" + lado]
        femur = np.flatnonzero(org["femur_" + lado].any((1, 2)))
        desde = max(int(zs[0]), int(femur[-1]) if len(femur) else int(zs[0]))
        if vaso.any():
            perto = nd.distance_transform_edt(~vaso, sampling=(1e3, *MM[1:])) <= margem.MARGEM_MM
            nos[desde:zs[-1] + 1] |= (perto & (vaso | ~fora) & (ct > margem.AR_HU))[desde:zs[-1] + 1]
    pecas, _ = nd.label(nos, np.ones((3, 3, 3)))
    boas = np.bincount(pecas.ravel()) * np.prod(MM) >= 1000
    boas[0] = False
    return boas[pecas] if boas.any() else None


def repartir_pela_rede(org, choi, cadeias, falta):
    """A mesma divisão de `repartir` quando falta o vaso ou o osso que a mede: cada voxel segue a cadeia da rede mais próxima."""
    import radai_pelve_cadeias as cd
    rot = np.zeros(choi.shape, np.uint8)
    for canal, nome in CADEIAS_DO_CHOI.items():
        rot[(choi == canal) & cadeias] = cd.NOMES.index(nome) + 1
    if not rot.any():
        raise ValueError("A rede não separou as cadeias.")
    solto = cadeias & (rot == 0)
    perto = nd.distance_transform_edt(rot == 0, sampling=MM, return_distances=False, return_indices=True)
    rot[solto] = rot[tuple(p[solto] for p in perto)]
    seguir_a_cadeia(rot, falta)
    femures = {lado: org["femur_" + lado] for _, lado in cd.LADOS}

    inteiro = next((m for m in femures.values() if m.any()), None)
    if inteiro is None:
        raise ValueError("Fêmur ausente.")
    return rot, cd.niveis({**org, **{"femur_" + lado: m if m.any() else inteiro for lado, m in femures.items()}},
                          dict(externa_E=choi == 10, externa_D=choi == 11), MM)


CAUSAS_DA_RECUSA = ("Continuidade insuficiente na pelve", "Vasos ilíacos externos ausentes", "Osso do quadril ausente", "Fêmur ausente", "Sacro ausente")


def causa_da_recusa(erro):
    """O texto da recusa quando ele diz algo ao médico; o resto fica só no registro."""
    texto = str(erro).strip().rstrip(".")
    texto = texto if texto in CAUSAS_DA_RECUSA else perfil.SEM_COMPOSICAO.rstrip(".")
    return texto[:1].lower() + texto[1:]


def por_que_recusou(ct, org, recusa):
    """As causas que o médico pode conferir na TC e que explicam a recusa. Sem causa visível, o que a composição disse."""
    causas = []
    if (ct >= METAL_HU).sum() * np.prod(MM) >= METAL_MIN_MM3:
        causas.append("há metal na pelve")
    inclinacao = inclinacao_da_bacia(org)
    graus = 0 if inclinacao is None else abs(float(np.degrees(np.arctan(inclinacao))))
    if graus >= PELVE_INCLINADA_GRAUS:
        causas.append("a bacia está rodada %d graus" % round(graus))
    return causas or [causa_da_recusa(recusa)]


def seguir_a_cadeia(rot, novo):
    """O que entrou depois da divisão recebe o rótulo da cadeia mais próxima no mesmo corte."""
    if novo.any():
        # GUARDA: dividir a união de novo moveria a fronteira e encolheria uma das cadeias.
        caixa = nd.find_objects(((rot > 0) | novo).astype(np.uint8))[0]
        r, n = rot[caixa], novo[caixa]
        perto = nd.distance_transform_edt(r == 0, sampling=(1e3, *MM[1:]), return_distances=False, return_indices=True)
        r[n] = r[tuple(p[n] for p in perto)]


def plato_de_l5(l5):
    """O corte do platô de cima de L5, na frente do corpo da vértebra. As facetas, atrás, sobem além dele."""
    if not l5.any():
        return len(l5) - 1
    x = int(np.median(np.where(l5)[2]))
    meio = l5[:, :, max(0, x - 5):x + 6].any(2)
    frente = int(np.flatnonzero(meio.any(0))[0])
    return int(np.median([np.flatnonzero(c)[-1] for c in meio[:, frente:frente + int(15 / MM[1])].T if c.any()]))


def alem_do_obturador(rot, marcos, cavidade):
    """O que a cadeia obturatória tem do outro lado do músculo, no canal e no forame obturado.

    Ela acaba no corte em que o músculo cruza: dali para baixo, a maior parte dela já está fora da cavidade da pelve.
    """
    import radai_pelve_cadeias as cd
    from radai_pelve_margem import NO_CORTE
    alem = np.zeros(rot.shape, bool)
    for l, _ in cd.LADOS:
        cadeia = rot == cd.NOMES.index("obturatoria_" + l) + 1
        cadeia[marcos["lados"][l]["cabeca"] + 1:] = False

        bolso = nd.binary_opening(cadeia & ~cavidade, np.ones((1, 3, 3), bool))
        pecas, _ = nd.label(cadeia & ~bolso, NO_CORTE)
        bolso |= (pecas > 0) & ~np.isin(pecas, pecas[cavidade])

        pecas, n = nd.label(cadeia, NO_CORTE)
        area, sobra = (np.bincount(pecas[m], minlength=n + 1) for m in (cadeia, cadeia & ~bolso))
        bolso |= cadeia & (2 * sobra < area)[pecas]
        dentro = np.flatnonzero(2 * (cadeia & ~bolso).sum((1, 2)) >= np.maximum(cadeia.sum((1, 2)), 1))
        if len(dentro):
            bolso[:dentro[0]] = cadeia[:dentro[0]]
        alem |= bolso
    return alem


def fora_da_drenagem(org, q, alvo, resto):
    proibido = resto | org["prostate"]
    for k in ("bone", "ps", "parede", "bl", "drawBl", "cbBl", "bow", "rectRaw", "drawRec", "utCB"):
        if k in q:
            proibido |= q[k]
    return proibido if alvo is None else proibido | alvo


def inclinacao_da_bacia(org):
    """Quanto a bacia desce por voxel para a esquerda, pelas cabeças dos fêmures. Sem as duas inteiras na TC, None."""
    centros, n = [], int(20 / MM[0])
    for lado in ("left", "right"):
        femur = org["femur_" + lado]
        z = np.flatnonzero(femur.any((1, 2)))
        if len(z) < n:
            return None
        centros.append(np.argwhere(femur[z[-1] - n + 1:z[-1] + 1]).mean(0))
    (_, ye, xe), (_, yd, xd) = centros
    return (ye - yd) / (xe - xd)


def margem_dos_vasos(ct, org, q, cadeias, alvo, cavidade, resto, inclinacao=None):
    """O que falta à união dos linfonodos até 7 mm das ilíacas."""
    import radai_pelve_margem as margem
    return margem.completar(cadeias, [org[k] for k in ILIACAS], ct, fora_da_drenagem(org, q, alvo, resto), cavidade, MM, inclinacao)


def fosso_das_comuns(ct, org, q, rot, alvo, resto, frente=False):
    """A gordura entre a ilíaca comum, o psoas e a vértebra, que a margem do vaso não alcança. frente: também a que vai reta do vaso ao psoas."""
    import radai_pelve_cadeias as cd
    import radai_pelve_margem as margem
    comuns = [rot == cd.NOMES.index("comum_" + l) + 1 for l in "ED"]
    vasos, fora, reta = [org[k] for k in ILIACAS], fora_da_drenagem(org, q, alvo, resto), False
    if frente:
        reta = margem.ate_o_psoas(rot > 0, comuns, vasos, [org["iliopsoas_left"], org["iliopsoas_right"]], fora, ct, MM)
    return reta | margem.fosso(comuns[0] | comuns[1] | reta, np.logical_or.reduce(vasos) | reta, q["bone"] | org["spine"], q["ps"], fora | (rot > 0) | reta, ct, MM)


def parede_pelvica(org, musculo, cavidade):
    osso = org["sacrum"] | org["hip_left"] | org["hip_right"] | org["femur_left"] | org["femur_right"]
    return osso | (musculo & ~cavidade)


def montar_reto(ct, org, reto, vizinhos, cavidade, musculo, rot=None, marcos=None, marco_sacral=None, discos=None, falta=None):
    """União de reto, mesorreto e mapa das cadeias que entram nela. Sem as cadeias (rot None), vale só o mesorreto."""
    import radai_pelve_reto as pr
    so_mesorreto, bifurcacao = rot is None, None
    if so_mesorreto:
        femur = org["femur_left"] | org["femur_right"]
        cabeca = int(np.flatnonzero(femur.any((1, 2))).max()) + 7
        marco_sacral = marco_do_sacro(org["sacrum"])
        rot = np.zeros(ct.shape, np.uint8)
    else:
        cabeca = max(p["cabeca"] for p in marcos["lados"].values()) + 7

        bifurcacao = max(p["bifurcacao"] for p in marcos["lados"].values())

    parede = parede_pelvica(org, musculo, cavidade) | org["spine"]
    if discos is not None:
        parede |= discos
    r = pr.montar(ct, reto, org["colon"], cavidade, vizinhos | org["urinary_bladder"] | org["small_bowel"], parede, rot, MM, marco_sacral, cabeca, bifurcacao, org["sacrum"],
                  s1=org.get("vertebrae_S1"), quadris=(org["hip_left"], org["hip_right"]),
                  veias=None if so_mesorreto else dict(D=org["iliac_vena_right"], E=org["iliac_vena_left"]), alca=org["small_bowel"], falta=falta)
    if so_mesorreto:
        return None, r["mesorreto"], None
    return r["uniao"], r["mesorreto"], r["rotulos"]


def montar_loja(ct, org, reto, bulbo, cavidade, musculo):
    """Alvo da próstata operada. Ele e a cadeia obturatória podem se sobrepor."""
    import radai_assoalho as assoalho
    import radai_pelve_loja as pl
    femur = org["femur_left"] | org["femur_right"]
    parede = parede_pelvica(org, musculo, cavidade)
    cav, _ = assoalho.refinar(ct, cavidade, org["urinary_bladder"] | org["prostate"] | reto, parede, MM,
                              int(np.flatnonzero(femur.any((1, 2))).max()) + 7)
    return pl.montar(ct, org["urinary_bladder"], reto, org["hip_left"], org["hip_right"], MM, cavidade=cav,
                     parede=parede & ~cav, bulbo=bulbo, prostata=org["prostate"],
                     intestino=org["small_bowel"] | (org["colon"] & ~reto))


def cortado_pela_borda(alvo, ref, caixa):
    """De que lado a TC acaba junto do alvo. A caixa envolve a TC, e numa série inclinada sobra vazio entre as duas.

    A folga é de um corte da série: a rede costuma deixar vazio o primeiro."""
    campo = transpor(np.ones(ref.GetSize()[::-1], bool), ref, caixa)
    n = int(round(ref.GetSpacing()[2] / caixa.GetSpacing()[2])) + 1
    campo = np.pad(campo, ((n, n), (0, 0), (0, 0)))
    return [lado for lado, k in (("inferior", 0), ("superior", 2 * n)) if (alvo & ~campo[k:k + len(alvo)]).any()]


VISCERAS = ("urinary_bladder", "small_bowel", "small_intestine", "colon", "duodenum")
OSSOS = ("sacrum", "hip_left", "hip_right", "femur_left", "femur_right", "spine",
         *("vertebrae_" + k for k in ("T12", "L1", "L2", "L3", "L4", "L5", "S1", "S2", "S3", "S4", "S5")))


def desenhar(ref, base, caixa, org, regioes, na_tc):
    """O contorno liso das regiões, cortado na TC pelo osso, pela bexiga e pelo intestino dela."""
    import radai_pelve_contorno as contorno
    def juntos(de, forma):
        a = np.zeros(forma, np.uint8)
        for tipo, nomes in ((contorno.VISCERA, VISCERAS), (contorno.OSSO, OSSOS)):
            for k in nomes:
                if k in de:
                    a[np.asarray(ler(de, k), bool)] = tipo
        return a
    return contorno.Desenho(regioes, caixa, na_tc, ref, juntos(org, regioes.shape), juntos(base, na_tc.shape))



DESCE_MM = 60.0



FEMORAIS = "Artérias femorais"


def pecas_em_volta(ref, base, caixa, ct, org, volume, rede, choi, reto, discos, marcos, pedidas, externa_no_volume, lisas, parede=None, femorais=None):
    """As peças que se somam ao volume pronto: (mapa na TC, desenho, {peça: o que faltou a ela}). `parede` é o músculo da parede da pelve.

    femorais recebe, na TC, a artéria seguida abaixo da ilíaca de cada lado."""
    import radai_pelve_contorno as contorno
    import radai_pelve_soma as soma
    desce = 0
    if "inguinal" in pedidas or "canal" in pedidas:
        desce = int(np.clip(round((caixa.GetOrigin()[2] - grade(ref).GetOrigin()[2]) / MM[0]), 0, DESCE_MM / MM[0]))
    if desce:
        (nx, ny, nz), (x, y, z) = caixa.GetSize(), caixa.GetOrigin()
        caixa = sitk.Image([nx, ny, nz + desce], sitk.sitkUInt8)
        caixa.SetSpacing(MM)
        caixa.SetOrigin((x, y, z - desce * MM[0]))
        ct = sitk.GetArrayFromImage(sitk.Resample(ref, caixa, sitk.Transform(), sitk.sitkLinear, -1024, sitk.sitkInt16))
        descer = lambda m: np.pad(m, ((desce, 0), (0, 0), (0, 0)))
        org = {k: transpor(ler(base, k), ref, caixa) if k in OSSOS[:5] else descer(m) for k, m in org.items()}
        volume, rede, choi, reto, discos = map(descer, (volume, rede, choi, reto, discos))
        parede = None if parede is None else descer(parede)
    marcos = dict(promontorio=marcos["promontorio"] + desce, lados={l: dict(cabeca=p["cabeca"] + desce) for l, p in marcos["lados"].items()})
    vaso = {l: org["iliac_artery_" + lado] | org["iliac_vena_" + lado] for l, lado, _ in soma.LADOS}
    barra = np.logical_or.reduce([org[k] for k in (*OSSOS[:6], "iliopsoas_left", "iliopsoas_right")])
    rede = soma.com_inguinais(rede, dict(D=(choi == 11, choi == 18), E=(choi == 10, choi == 17)), vaso, barra, marcos, MM, not externa_no_volume)
    seguidos = {}
    pecas, falhas = soma.sem_musculo(ct, org, volume, rede, vaso, marcos, MM, reto, discos, pedidas, externa_no_volume, parede, seguidos)
    if femorais is not None:
        femorais.update({k: transpor(m, caixa, ref) for k, m in seguidos.items() if m.any()})
    if "canal" in falhas:

        pecas.pop("reto", None)
    mapa = soma.num_mapa({k: m for k, m in pecas.items() if k not in falhas}, rede, volume)
    if not mapa.any():
        return None, None, falhas

    cx = soma._em_volta(mapa > 0, (3, 3, 3))
    longe, perto = nd.distance_transform_edt(mapa[cx] == 0, return_indices=True)
    dentro = volume[cx] & (longe <= 2)
    mapa[cx][dentro] = mapa[cx][tuple(p[dentro] for p in perto)]
    na_tc, numeros = transpor(mapa, caixa, ref, True), np.array([0, *contorno.SOMADAS, contorno.PASSAGEM], np.uint8)
    desenho = desenhar(ref, base, caixa, org, mapa, na_tc).trocar(numeros) if lisas else None
    return numeros[na_tc], desenho, falhas


def processar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria=None, motivos=None, notas=None, avisos=None):
    antes = torch.get_num_threads()
    try:
        torch.set_num_threads(min(antes, 4))
        return executar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria, motivos, notas, avisos)
    finally:
        torch.set_num_threads(antes)


def executar(ref, cruas, pedido, python, dispositivo, log, cancelar, memoria=None, motivos=None, notas=None, avisos=None):
    """memoria guarda as previsões das redes entre pedidos da mesma TC. motivos recebe por que algo não saiu.

    notas recebe, por estrutura entregue, o que conferir nela: a que saiu incompleta e a que se apoia em vaso estimado.
    avisos recebe o que vai ao cartão da fila, em partes que a tela traduz.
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
    sem_drenagens = pedido.get("drenagens") is False
    def aviso(texto, das_drenagens=False):
        etapa(texto)
        if motivos is not None and not (das_drenagens and sem_drenagens):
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
            gland = buscar_glandulas(ref, caixa, cruas, org, base, python, dispositivo, log, cancelar, cod != "reto_pelve")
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
    do_reto = []
    if cod in perfil.ALVO_MONTADO:

        reto = gland["rectRaw"] if gland is not None else reto_da_tc(ref, caixa, base, cb, python, dispositivo, log,
                                                                     cod != "reto_pelve", do_reto.append)
        for texto in do_reto:
            aviso(texto)
    if cod == "loja_prostatica" and org["prostate"].sum() * np.prod(MM) > PROSTATA_PRESENTE_MM3:
        etapa("Há próstata visível nesta TC. Confira se o protocolo é o de próstata operada.")
    feminino = cod not in ("prostata_pelve", "reto_pelve") or gland is None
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
                do_reto.append(perfil.RETO_NO_UTERO % ("%.1f" % sobra_ml).replace(".", ","))
                memoria[RETO_NO_UTERO] = transpor(inteiro & ~reto, caixa, ref)
                etapa(do_reto[-1])
        q.update(utCB=ut, rectRaw=cb==3, cbBl=cb==4)
    else:
        q.update(gland, bulb=a==6)
    cavidade = guardar("Cavidade abdominal", lambda: limite(cav, ct, org["spine"]))
    discos = guardar("Discos intervertebrais", lambda: limite(disc, ct, org["spine"], True))
    musculo, fim = guardar("Musculatura", lambda: muscular(musc, ct, q["fem"]))
    etapa("Compondo contornos para revisão")
    rot, reserva = None, []
    try:

        uniao, cadeias, alvo = compor19(q, ct, org if cod == "reto_pelve" else cabecas_juntas(org), feminino, musculo.copy(), fim, cavidade.copy(), discos.copy())
    except (ValueError, AssertionError) as recusa:
        # GUARDA: a composição também recusa a anatomia por assert; o alvo montado não depende dela.
        if cod not in perfil.ALVO_MONTADO:
            raise recusa if isinstance(recusa, ValueError) else ValueError(perfil.SEM_COMPOSICAO) from recusa
        # GUARDA: a recusa por assert não traz texto. A linha que recusou vai para o registro, senão ninguém descobre a causa.
        onde = traceback.extract_tb(recusa.__traceback__)[-1]
        etapa("Drenagens recusadas em %s, linha %d: %s" % (os.path.basename(onde.filename), onde.lineno, str(recusa) or onde.line))
        uniao = alvo = None
        cadeias = nos_da_rede(ct, org, q, ch, cavidade, musculo | discos | reto)
        if cadeias is None:
            aviso("Drenagens sem confirmação. Segue só " + ("a loja prostática." if cod == "loja_prostatica" else "o mesorreto."), True)
        else:
            uniao, reserva = cadeias.copy(), por_que_recusou(ct, org, recusa)
            q["marco_sacral"] = marco_do_sacro(org["sacrum"])
    if cadeias is not None:
        resto = musculo | discos | (reto if cod in perfil.ALVO_MONTADO else False)
        fora_do_alvo = True if alvo is None else ~alvo
        if cod == "loja_prostatica":
            cadeias = cadeias & (np.arange(len(cadeias)) <= plato_de_l5(org["vertebrae_L5"]))[:, None, None]

        inclinacao = None if cod == "reto_pelve" else inclinacao_da_bacia(org)
        if inclinacao is not None:
            import radai_pelve_margem as margem
            sobra = margem.avanco(cadeias, [org[k] for k in ILIACAS], inclinacao, MM)
            uniao, cadeias = uniao & ~(sobra & fora_do_alvo), cadeias & ~sobra
        falta = margem_dos_vasos(ct, org, q, cadeias, alvo, cavidade, resto, inclinacao)
        antes, uniao, cadeias = cadeias, uniao | falta, cadeias | falta
        try:
            try:
                rot, marcos = repartir(org, ch, antes, falta)
            except ValueError as sem_marco:
                if cod not in perfil.ALVO_MONTADO:
                    raise
                rot, marcos = repartir_pela_rede(org, ch, antes, falta)
                etapa("Divisão das cadeias pela rede: " + str(sem_marco))
                reserva.append(causa_da_recusa(sem_marco))
            atras = fosso_das_comuns(ct, org, q, rot, alvo, resto, inclinacao is not None)
            if inclinacao is not None:

                atras &= ~nd.binary_closing(q["bone"] | org["spine"] | discos, iterations=2)
                atras = margem.acertar(atras, cadeias, q["ps"], inclinacao, MM)
            seguir_a_cadeia(rot, atras)
            falta, uniao, cadeias = falta | atras, uniao | atras, cadeias | atras
            if cod != "reto_pelve":

                alem = alem_do_obturador(rot, marcos, cavidade)
                if inclinacao is not None:
                    alem |= margem.pontas(cadeias & ~alem, [org[k] for k in ILIACAS], inclinacao, MM)
                rot[alem] = 0
                uniao, cadeias = uniao & ~(alem & fora_do_alvo), cadeias & ~alem
        except ValueError:
            if cod == "reto_pelve":
                cadeias = None
                aviso("Cadeias sem separação confiável. Segue só o mesorreto.")
            else:
                aviso("Cadeias sem separação confiável. Segue a união dos linfonodos.", True)
    cortes, recusado, rede = [], "", rot
    try:
        if cod == "reto_pelve":
            if alvo is None:
                # GUARDA: o rótulo 2 da rede ginecológica é o saco intestinal. Ele cobre o reto alto e não é vizinho do alvo.
                alvo = q["utCB"] if feminino else q["pr"] | q["sv"]
            vizinhos = alvo | org["prostate"]
            uniao, alvo, rot = (montar_reto(ct, org, reto, vizinhos, cavidade, musculo, discos=discos) if cadeias is None else
                                montar_reto(ct, org, reto, vizinhos, cavidade, musculo, rot, marcos, q["marco_sacral"], discos, falta))
        elif cod == "loja_prostatica":
            alvo, limites = montar_loja(ct, org, reto, a == 6, cavidade, musculo)
            uniao, cortes = alvo if cadeias is None else alvo | cadeias, limites["cortado"]
    except ValueError as recusa:
        # GUARDA: sem o mesorreto ou a loja, as cadeias já separadas continuam válidas.
        if cadeias is None:
            raise
        uniao, alvo, recusado = None, np.zeros_like(cadeias), " " + str(recusa)
    def original(a, rotulos=False):
        return transpor(a, caixa, ref, rotulos)
    import radai_pelve_contorno as contorno
    if rot is not None and cod != "reto_pelve":
        # GUARDA: a divisão é a mesma com e sem as peças. Assim o volume principal não muda quando se soma ou se tira uma delas.
        from radai_pelve_soma import encaixe
        rot = encaixe(rot, alvo if cod else np.zeros_like(cadeias), MM, contorno.ALTAS[0], contorno.BAIXAS[0])
        rede = contorno.sem_pontas(rot)
    regioes = contorno.regioes(rot, cadeias, alvo if cod else None, uniao if cod else None)
    na_tc, desenho = original(regioes, True), None
    if na_tc.any():
        etapa("Desenhando os contornos na TC")
        try:
            desenho = desenhar(ref, base, caixa, org, regioes, na_tc)
            na_tc = desenho.mapa()
        except (ValueError, IndexError, RuntimeError, MemoryError) as erro:
            # GUARDA: o contorno liso é acabamento. Sem ele, a estrutura sai pela máscara do vizinho mais próximo.
            desenho = None
            etapa("Contorno liso não se aplica a esta série (%s). Os contornos saem pela máscara." % type(erro).__name__)

    tudo, completo, montadas, falhas = na_tc, desenho, (), {}
    if rot is not None and not sem_drenagens:
        somar, novas, das_novas = perfil.somadas(pedido), None, None
        no_volume = ("comum", "externa") if cod == "reto_pelve" else somar
        escolher = lambda lados: contorno.escolha("comum" in no_volume, "externa" in no_volume, lados)
        montadas = [p for p in somar if cod == "reto_pelve" or p == "inguinal"]
        if montadas:
            etapa("Montando as peças que se somam")
            volume = escolher((0, 1) if "inguinal" in montadas else ())[regioes] > 0
            try:
                novas, das_novas, falhas = pecas_em_volta(ref, base, caixa, ct, org, volume, rede, ch, reto if cod in perfil.ALVO_MONTADO else q["rectRaw"], discos, marcos,
                                                          montadas, cod != "reto_pelve" and "externa" in somar, desenho is not None, musculo & ~cavidade, memoria.setdefault(FEMORAIS, {}))
            except (ValueError, IndexError, RuntimeError, MemoryError) as erro:
                # GUARDA: a peça é um acréscimo. Quando ela falha, o volume principal sai do mesmo jeito.
                etapa("Peças não montadas (%s)" % type(erro).__name__)
                falhas = dict.fromkeys(montadas, "falha ao montar")
        tabela = escolher([i for i in (0, 1) if novas is not None and (novas == contorno.SOMADAS[4 + i]).any()])
        tudo = na_tc = tabela[na_tc]
        if desenho is not None:
            completo = desenho = desenho.trocar(tabela)
            if das_novas is not None:
                completo = desenho.somar(das_novas)
                tudo = completo.mapa()
        elif novas is not None:
            tudo = np.where(na_tc > 0, na_tc, novas)
    parte = lambda codigos: contorno.soma(na_tc, codigos)
    prim = parte(contorno.ALVO) if cod and alvo.any() else None
    if cod in perfil.ALVO_MONTADO:
        na_borda = cortado_pela_borda(alvo, ref, caixa) if prim is not None else ()
        cortes = [lado for lado in ("inferior", "superior") if lado in cortes or lado in na_borda]
        if prim is None:
            aviso(("A loja prostática" if cod == "loja_prostatica" else "O mesorreto") + " não se formou nesta TC." + recusado)
        elif cortes:
            texto = perfil.INCOMPLETA + " e do ".join(cortes) + "."
            aviso(perfil.PERFIS[cod][4] + ". " + texto)
            notas.update({nome: texto for nome in (perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod])})
        if do_reto and prim is not None:
            for nome in (perfil.PERFIS[cod][4], perfil.ALVO_MONTADO[cod]):
                notas[nome] = " ".join(filter(None, (notas.get(nome), *do_reto)))

    no_alvo = na_tc if cod == "reto_pelve" else tudo
    saida = perfil.estruturas(cod, avulsa=pedido.get("avulsa",False),
                              primario_confiavel=prim is not None, primario=prim,
                              cadeias=None if cadeias is None else contorno.soma(no_alvo, contorno.NOS),
                              uniao=contorno.soma(tudo, contorno.VOLUME if cod == "reto_pelve" else contorno.TODAS) if cod and uniao is not None else None,
                              separadas=None if rot is None else contorno.cadeias(na_tc))
    pecas = {n: (c,) for n, c in zip(perfil.NOMES_DAS_PECAS, contorno.SOMADAS) if saida and any(n in perfil.PECAS[p] for p in montadas) and (tudo == c).any()}
    com_pecas = [n for n in saida if n in (*perfil.RESULTADOS, perfil.ALVO_MONTADO["loja_prostatica"])]
    if pecas and cod == "reto_pelve":
        com_pecas = [perfil.RESULTADOS[0]]
        saida[com_pecas[0]] = contorno.soma(tudo, contorno.TODAS)
    import engine
    saida.update({n: engine.MascaraCompacta.de(contorno.soma(tudo, c)) for n, c in pecas.items()})
    if rot is None and cadeias is not None and pedido.get("somar") is not None:
        falta = "As cadeias não se separaram nesta TC. Nada foi somado nem tirado das drenagens."
        aviso(falta)
        notas.update({n: " ".join(filter(None, (notas.get(n), falta))) for n in com_pecas})
    if reserva and cadeias is not None:
        texto = perfil.DRENAGENS_DE_RESERVA % " e ".join(reserva)
        prometidas = perfil.CADEIAS_DO_RETO if cod == "reto_pelve" else perfil.CADEIAS
        sem = [n for n in prometidas if n not in saida] if rot is not None else []
        if sem:
            texto += " " + perfil.NAO_SE_FORMARAM % ", ".join(sem)
        aviso(texto, True)
        if avisos is not None and not sem_drenagens:
            avisos.append({"tipo": "reserva", "nomes": sem, "causas": reserva})
        for n in saida:
            if n != perfil.PERFIS[cod][4]:
                notas[n] = " ".join(filter(None, (notas.get(n), texto)))
    for peca, falta in falhas.items():
        nomes = perfil.nomes_da_peca(peca)
        notas.update(dict.fromkeys(nomes, falta))
        for n in com_pecas:
            notas[n] = " ".join(filter(None, (notas.get(n), "Sem %s: %s." % (" e ".join(nomes), falta))))
    if sem_drenagens:
        # GUARDA: as cadeias são calculadas do mesmo jeito, para a loja sair igual à do pedido com drenagens.
        saida = {n: m for n, m in saida.items() if n in perfil.entregas(cod, drenagens=False)}
    if desenho is not None:
        from radai_lung_vasos import empacotar
        codigos = {n: contorno.da_cadeia(i) for i, n in enumerate(perfil.CADEIAS, 1)}
        codigos.update({perfil.RESULTADOS[1]: contorno.NOS, **({perfil.PERFIS[cod][4]: contorno.ALVO} if cod else {}), **pecas})
        # GUARDA: só a peça e a soma saem do desenho completo. O encontro das bordas nele fica a centésimos de pixel do de sempre.
        do_completo = {*pecas, *com_pecas} if completo is not desenho else set()
        if cod == "reto_pelve" and (tudo == contorno.PASSAGEM).any():
            volume = perfil.ALVO_MONTADO[cod]
            do_completo.add(volume)
            codigos[volume] = contorno.VOLUME
        for de, nomes in ((desenho, [n for n in saida if n not in do_completo]), (completo, do_completo)):
            for nome, aneis in de.aneis({n: codigos.get(n, contorno.TODAS) for n in nomes}).items():
                saida[nome] = engine.MascaraCompacta.de(saida[nome])
                saida[nome].aneis = empacotar(aneis)
    for nome in perfil.ao_redor_dos_vasos(saida, estimadas):
        notas[nome] = " ".join(filter(None, (notas.get(nome), perfil.VASO_ESTIMADO)))
    return saida
