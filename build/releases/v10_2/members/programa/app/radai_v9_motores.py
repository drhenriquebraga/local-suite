"""Inferência das fontes 9.0 na geometria da série que originará o RTSTRUCT."""
import math
import hashlib
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import radai_musculos_ombro as ombro
import radai_v9_caixas as campos
from radai_modes import MODO_AUTO, normalizar_modo


CUBERO = dict(enumerate(("brain", "brain_brainstem", "spinal_canal", "eye", "optic_nerve",
    "inner_ear", "parotid_gland", "mandible", "tmj", "oral_cavity", "lips", "submandibular_gland",
    "larynx", "pharyngeal_constrictor_superior", "pharyngeal_constrictor_middle",
    "pharyngeal_constrictor_inferior", "thyroid_gland", "esophagus", "esophageal_inlet"), 1))
CADS556 = {7: "prostate", 8: "seminal_vesicle"}
CADS558 = dict(enumerate(("carotid_artery_left", "carotid_artery_right", "arytenoid_cartilage", "mandible",
    "brain_brainstem", "buccal_mucosa", "oral_cavity", "cochlea_left", "cochlea_right", "cricopharyngeus",
    "esophagus", "eye_anterior_left", "eye_anterior_right", "eye_posterior_left", "eye_posterior_right",
    "lacrimal_gland_left", "lacrimal_gland_right", "submandibular_gland_left", "submandibular_gland_right",
    "thyroid_gland", "glottis", "supraglottis", "lips", "optic_chiasm", "optic_nerve_left",
    "optic_nerve_right", "parotid_gland_left", "parotid_gland_right", "pituitary"), 1))
BILATERAIS = {"eye", "optic_nerve", "inner_ear", "parotid_gland", "tmj", "submandibular_gland"}
MODELOS = {
    "cubero_hn": ("cubero_hn", "Dataset355_CuberoCT/nnUNetTrainer__nnUNetPlans__3d_fullres", "0"),
    "cads_558": ("cads_558", "Dataset558_OAR258/nnUNetTrainerNoMirroring__nnUNetResEncUNetLPlans__3d_fullres", "all"),
    "cads_556_prostate": ("cads_open", "Dataset556_GC256/nnUNetTrainerNoMirroring__nnUNetResEncUNetLPlans__3d_fullres", "all"),
    "moose_lv": ("moose", "Dataset888_Cardiac/nnUNetTrainer_2000epochs_NoMirroring__nnUNetPlans__3d_fullres", "all"),
}


ASSINATURAS_DOS_ROTULOS = {
    "cubero_hn": "3f8c54eb09811013ecdd94f11fabfdfca5a03c208f52a0014ac50b1551bbed2b",
    "cads_558": "4e21c7ec4abb482fba7d9fee3aaedcd070a43d76d6a44d9480ee69cd94dde6f5",
    "cads_556_prostate": "e12934d29897cba7e3e540828bf4a6b2b3317c167a5a08c4f596aa7bf296323e",
    "moose_lv": "7b9d8097b2a3d6c3a63f5ceab9571f972750e53af2d8a41e9ddd603e47d99dd6"
}
CAIXA_DA_VESICULA = "pelve"
MARGEM_VESICULA_MM = 20
MARGEM_DO_VE_MM = 30


class PesoIncompleto(RuntimeError):
    pass


class AnatomiaAusente(ValueError):
    pass


class LateralidadeRecusada(ValueError):
    def __init__(self, roi):
        self.roi = roi
        super().__init__("A lateralidade DICOM não confirmou a estrutura " + roi + ".")


def evento(task, erro):
    from radai_falhas import classificar_falha, sem_caminho_nem_uid
    if isinstance(erro, LateralidadeRecusada):
        return {"task": task, "classe": "lateralidade_recusada", "roi": erro.roi}
    if isinstance(erro, AnatomiaAusente):
        classe = "inelegivel"
    elif isinstance(erro, PesoIncompleto):
        classe = "pacote_incompleto"
    else:
        classe = "erro_execucao"
    item = {"task": task, "classe": classe, "erro": sem_caminho_nem_uid(str(erro))[:300]}
    if classe == "erro_execucao":
        item["classe_retry"] = classificar_falha(erro)
        if isinstance(erro, MemoryError) or getattr(erro, 'errno', None) == 12:
            item['categoria_tecnica'] = 'memory'
        elif isinstance(erro, PermissionError):
            item['categoria_tecnica'] = 'permissions'
        elif isinstance(erro, TimeoutError):
            item['categoria_tecnica'] = 'timeout'
        elif getattr(erro, 'errno', None) == 28 or getattr(erro, 'winerror', None) == 112:
            item['categoria_tecnica'] = 'disk'
    return item


def registrar_evento(registro, falharam, task, erro):
    import radai_records
    item = evento(task, erro)
    eventos = registro.setdefault("eventos_motores", [])
    if item not in eventos:
        eventos.append(item)
    if item["classe"] in ("pacote_incompleto", "erro_execucao") and item not in falharam:
        falharam.append(item)
    radai_records.medir_task(task, evento_modelo=item)


def _estado_erro(e):
    if isinstance(e, AnatomiaAusente):
        return "not_applicable"
    if isinstance(e, PesoIncompleto):
        return "missing_weights"
    return "failed"


def estruturas(task):
    if task == "cubero_hn":
        return tuple(k + lado for k in CUBERO.values() for lado in (("_left", "_right") if k in BILATERAIS else ("",)))
    if task == "cads_558":
        return tuple(k for k in CADS558.values() if not k.startswith(("eye_anterior", "eye_posterior"))) + ("eye_left", "eye_right")
    if task == "moose_lv":
        from radai_fontes_v9 import ELEITAS
        return tuple(sorted(ELEITAS[task]))
    if task == ombro.IDENT:
        return ombro.estruturas()
    return {"cads_556_prostate": tuple(CADS556.values())}[task]


def pasta(task, raiz_modelos=None):
    import radai_models
    grupo, treinador, _ = MODELOS[task]
    base = Path(raiz_modelos)/grupo if raiz_modelos is not None else radai_models.pasta_do_modelo(grupo)
    return Path(base) / treinador


PESO_INCOMPLETO = "Peso incompleto nesta estação. Para completar: rode o instalador desta versão com internet ou com o pacote completo no pendrive."


def disponivel(task, raiz_modelos=None):
    p = pasta(task, raiz_modelos)
    arquivos = ("dataset.json", "plans.json", "fold_"+MODELOS[task][2]+"/checkpoint_final.pth")
    if not all((p/n).is_file() for n in arquivos):
        return False, PESO_INCOMPLETO
    try:
        labels = json.loads((p/"dataset.json").read_text(encoding="utf-8"))["labels"]
        classes = sorted((int(v),str(n)) for n,v in labels.items())
        tabela = json.dumps(classes,ensure_ascii=True,separators=(",",":")).encode("ascii")
        if hashlib.sha256(tabela).hexdigest() != ASSINATURAS_DOS_ROTULOS[task]:
            return False, "As classes desses pesos divergem da tabela validada."
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return False, "Tabela de classes dos pesos indisponível."
    return True, ""


def reorientar(ref, orientacao):
    import SimpleITK as sitk
    return sitk.DICOMOrient(ref, orientacao)


def espelhar_x(img):
    """Inverter o conteúdo na largura do volume canônico, conservando sua grade."""
    import SimpleITK as sitk
    outra = sitk.GetImageFromArray(np.ascontiguousarray(sitk.GetArrayViewFromImage(img)[:, :, ::-1]))
    outra.CopyInformation(img)
    return outra


def voltar_grade(pred, entrada, ref, espelho=False):
    import SimpleITK as sitk
    from engine import _mesma_grade_para_rotulos
    if not _mesma_grade_para_rotulos(pred, entrada):
        raise ValueError("Grade física devolvida pela rede difere da entrada.")
    if espelho:
        pred = espelhar_x(pred)
    orientacao = sitk.DICOMOrientImageFilter_GetOrientationFromDirectionCosines(ref.GetDirection())
    restaurada = reorientar(pred, orientacao)
    if not _mesma_grade_para_rotulos(restaurada, ref):
        raise ValueError("Falha ao restaurar a geometria DICOM do recorte.")
    return restaurada


def _ponto_x(ref, m):
    from scipy.ndimage import center_of_mass
    coord = [float(x + a.start) for x, a in zip(center_of_mass(m._sub), m.caixa)]
    return ref.TransformContinuousIndexToPhysicalPoint(tuple(reversed(coord)))[0]


def _dividir(m, ref, meio):
    """Plano sagital físico da anatomia; nomes L/R independem da ordem dos voxels."""
    from engine import MascaraCompacta
    sub = m._sub
    d = np.asarray(ref.GetDirection()).reshape(3, 3)[0] * ref.GetSpacing()
    eixos = [np.arange(b.start,b.stop) * c for b,c in zip(m.caixa, reversed(d))]
    x = ref.GetOrigin()[0] + eixos[0][:,None,None] + eixos[1][None,:,None] + eixos[2][None,None,:]
    for lado, selecao in (("left", x >= meio), ("right", x < meio)):
        compacto = MascaraCompacta.de(sub & selecao)
        if compacto.caixa:
            cx = tuple(slice(s.start+b.start, s.stop+b.start) for s,b in zip(compacto.caixa,m.caixa))
            yield lado, MascaraCompacta(m.shape, cx, compacto._sub)


def _prever(task, rec, caixa, forma, python_exe, device, log, cancelado, raiz_modelos, espelho, tabela, timeout_s, dados=None, campo_amplo=False, reservas=None):
    import SimpleITK as sitk
    import radai_cads_engine as motor
    from radai_rotulos import mascaras_compactas
    if dados is None:
        dados = {}


    extrair = {**(reservas or {}), **tabela}
    classes_cache = CADS556 if task == "cads_556_prostate" else extrair
    def executar():
        dados["dispositivo_real"] = device
        entrada = reorientar(rec, "LPS" if task == "cubero_hn" else "RAS")
        if espelho:
            entrada = espelhar_x(entrada)
        if task == "cubero_hn":
            entrada = sitk.Cast(entrada,sitk.sitkFloat32)*0.04 + 20.0
        with TemporaryDirectory(prefix="radai_oar_v9_") as tmp:
            ent, saida = Path(tmp)/"ct_0000.nii.gz", Path(tmp)/"rotulos.nii.gz"
            sitk.WriteImage(entrada, str(ent))
            def inferir(dispositivo):
                return motor.rodar(str(ent), str(saida), python_exe=python_exe, dispositivo=dispositivo,
                        timeout_s=timeout_s, log=log, cancelado=cancelado, pasta_treinada=str(pasta(task,raiz_modelos)),
                        dobra=MODELOS[task][2], nome=task, medidas=dados)
            ok, msg = inferir(device)
            if not ok and str(device).lower() != "cpu" and not (cancelado and cancelado()):
                from radai_hnlnl_engine import erro_de_placa
                if erro_de_placa(RuntimeError(msg)):
                    if log:
                        log("%s: a GPU recusou a inferência; repetindo na CPU com o mesmo modelo e recorte." % task)
                    dados.update(dispositivo_real="cpu", recuo_cpu=True)
                    ok, msg = inferir("cpu")
            if not ok:
                raise RuntimeError(msg)
            pred = voltar_grade(sitk.ReadImage(str(saida)), entrada, rec, espelho)
            arr = sitk.GetArrayViewFromImage(pred)
            if arr.dtype.kind not in "iu" or arr.max(initial=0) > {"cubero_hn":19,"cads_558":29,"moose_lv":13,"cads_556_prostate":15}[task]:
                raise ValueError("Rótulos do modelo incompatíveis com esta versão.")
            selecao = np.arange(256, dtype=np.uint8)
            selecao[~np.isin(selecao, tuple(classes_cache))] = 0
            return selecao[arr]
    import radai_cache_tasks as cache
    identificador = task
    if espelho:
        identificador += "_espelho_coclea" if 9 in tabela else "_espelho_orbita"
    if campo_amplo:
        identificador += "_campo_amplo"
    def pesos():
        pasta_peso = pasta(task,raiz_modelos)
        return (pasta_peso/"plans.json",pasta_peso/"dataset.json",
                pasta_peso/("fold_"+MODELOS[task][2])/"checkpoint_final.pth")
    def obter(classes):
        versao = "v9a-dicom:" + ",".join(str(i) for i in sorted(classes))
        return cache.rotulos_de_motor(identificador, [v for eixo in caixa for v in eixo],
            tuple(reversed(rec.GetSize())), device, versao, pesos, executar, dados)

    try:
        rotulos = obter(classes_cache)
    except cache.ReprocessamentoSemMapa:

        if not reservas and (task != "cads_556_prostate" or set(tabela) != {8}):
            raise
        rotulos = obter(tabela)
    cache.registrar_fonte_v9(identificador)
    return mascaras_compactas(rotulos,extrair,forma,tuple(lo for lo,hi in caixa))



def _caixa(task, ref, base, cruas, avulsa, heart_ai=None):
    if task in ("cubero_hn","cads_558"):
        return campos.cabeca_pescoco(ref, base, completo=avulsa)
    if task == "moose_lv":
        if heart_ai is None:
            return None
        return campos.caixa_ancoras(ref, {"heart":heart_ai}, ("heart",), MARGEM_DO_VE_MM)
    if avulsa and CAIXA_DA_VESICULA is None:
        return tuple((0,n) for n in reversed(ref.GetSize()))
    if CAIXA_DA_VESICULA == "pelve":
        return campos.caixa_ancoras(ref, base, ("prostate", "urinary_bladder", "sacrum", "hip_left", "hip_right"),
                                    MARGEM_VESICULA_MM)
    return None


def face_artificial(resultado, caixa, forma, espacamento_xyz):
    """Rótulo e eixo da primeira face atingida; uma borda da própria TC é natural."""
    for nome, mascara in resultado.items():
        for eixo, ((lo, hi), lim, passo, voxels) in enumerate(zip(
                caixa, forma, reversed(espacamento_xyz), mascara.caixa)):
            guarda = int(math.ceil(5.0/passo))
            if lo > 0 and voxels.start < lo + guarda or hi < lim and voxels.stop > hi - guarda:
                return nome, "zyx"[eixo]
    return None, None


def contornar(task, ref, cruas, *, python_exe=None, dispositivo="cpu", log=None, cancelado=None,
              raiz_modelos=None, avulsa=False, destinos=None, timeout_s=None, heart_ai=None, ao_medir=None, ao_recusar=None,
              reservas=()):
    from radai_output import cruas_da_base
    from engine import _uniao_compacta
    from radai_cache_tasks import ReprocessamentoSemMapa
    base = cruas_da_base(cruas)
    if base is None:
        raise AnatomiaAusente("A TC não contém a base anatômica desta tarefa.")
    if task == ombro.IDENT:
        return ombro.contornar(ref, base, python_exe=python_exe, dispositivo=dispositivo, log=log, cancelado=cancelado, destinos=destinos)
    ok,msg = disponivel(task,raiz_modelos)
    if not ok:
        raise PesoIncompleto(msg + " Refaça o preparo do pacote na estação.")
    alvos = set(estruturas(task) if destinos is None else destinos)
    reservas = set(reservas) - alvos
    tabela_reserva = {i:n for i,n in (CUBERO if task == "cubero_hn" else CADS558).items()
                      if n in reservas or (task == "cubero_hn" and n in BILATERAIS
                      and any(n+s in reservas for s in ("_left","_right")))}
    if task == "cads_558":

        tabela_reserva.pop(25, None)
        if "eye_right" in reservas:
            tabela_reserva.update({i: CADS558[i] for i in (13, 15)})
    opcionais = {}
    cx = _caixa(task,ref,base,cruas,avulsa,heart_ai)
    if task == "cubero_hn" and {"optic_nerve_left", "optic_nerve_right"} & alvos and cx is not None:
        orbita = campos.caixa_de_grupo(ref, base, "orbitas")
        if orbita is not None:
            cx = campos.unir([cx, orbita])
        else:
            cx = campos.cabeca_pescoco(ref, base, completo=True)
    if cx is None:
        raise AnatomiaAusente("Sem caixa anatômica qualificada para " + task)
    forma = tuple(reversed(ref.GetSize()))
    def recusar(nome):
        e = LateralidadeRecusada(nome)
        if log:
            log("%s: %s" % (task, e))
        if ao_recusar:
            ao_recusar(task, e)

    def margem_usada(margem_grupo, ampla):
        if task == "moose_lv":
            return 70 if ampla else MARGEM_DO_VE_MM
        if task == "cads_556_prostate":
            return MARGEM_VESICULA_MM if CAIXA_DA_VESICULA == "pelve" else None
        if not ampla and margem_grupo is not None:
            return margem_grupo

        return None

    def guardar_reserva(nome, mascara, c):
        destino = "eye_right" if nome in ("eye_anterior_right","eye_posterior_right") else nome
        if destino in reservas and nome not in opcionais:
            if face_artificial({nome:mascara},c,forma,ref.GetSpacing())[1] is None:
                opcionais[nome] = mascara

    def uma_previsao(c, tabela, espelho=False, campo_amplo=False, margem_grupo=None):
        rec = ref[tuple(slice(a,b) for a,b in reversed(c))]
        t0 = time.monotonic()
        if log:
            log("%s: caixa zyx %s, %.1f%% da TC%s" % (task, c,100 * math.prod(b-a for a,b in c)/math.prod(forma),
                ", espelhada" if espelho else ""))
        dados = {}

        adicionais = {i:n for i,n in tabela_reserva.items() if i not in tabela and not espelho}
        op = {"reservas": adicionais} if adicionais else {}
        masks = _prever(task,rec,c,forma,python_exe,dispositivo,log,cancelado,raiz_modelos,espelho,tabela,timeout_s,dados,campo_amplo,**op)
        for n in adicionais.values():
            m = masks.pop(n, None)
            if m is None:
                continue
            if task == "cubero_hn" and n in BILATERAIS:
                if meio is not None:
                    for lado, parte in _dividir(m, ref, meio):
                        guardar_reserva(n+"_"+lado, parte, c)
            else:
                guardar_reserva(n, m, c)
        duracao = time.monotonic() - t0
        import radai_records
        nome_face, eixo = face_artificial(masks,c,forma,ref.GetSpacing())
        rotulo = next((i for i, nome in tabela.items() if nome == nome_face), None)
        medir = ao_medir or radai_records.medir_task
        medir(task, caixa={"zyx": c, "fracao": math.prod(b-a for a,b in c)/math.prod(forma),
            "margem_mm": margem_usada(margem_grupo,campo_amplo),
            "inferencia_s": 0.0 if dados.get("do_cache") else round(duracao,2),
            "janelas": 0 if dados.get("do_cache") else dados.get("janelas"), "sem_localizador": False,
            "vazia": not bool(masks), "guarda": eixo is not None, "face_eixo": eixo, "face_rotulo": rotulo,
            "repeticao": campo_amplo}, dispositivo=str(dados.get("dispositivo_real", dispositivo)).split(":")[0],
            recuo=dados.get("recuo_cpu") and not dados.get("do_cache"),
            pico=dados if not dados.get("do_cache") else None, cache={"lido": dados.get("do_cache",False)})
        if log:
            log("%s: %.1f s, %d rótulos" % (task,duracao,len(masks)))
        return masks

    def prever(c, tabela, espelho=False, margem_grupo=None, separar=None):
        resultado = uma_previsao(c,tabela,espelho,margem_grupo=margem_grupo)
        if separar:
            resultado = separar(resultado, c)
        alvos_campo = (alvos if separar and meio is not None else
                       set(tabela.values()) if margem_grupo is not None and espelho else set())
        faltantes = set(alvos_campo).difference(resultado)
        bordas = {n: eixo for n, m in resultado.items()
                  if (eixo := face_artificial({n:m},c,forma,ref.GetSpacing())[1]) is not None}
        if bordas:
            nome = next(iter(bordas))
            motivo = "%s atingiu a guarda de 5 mm da face artificial em %s" % (nome,bordas[nome])
        elif faltantes:
            motivo = "classe necessária ausente no recorte: " + ", ".join(sorted(faltantes))
        elif not resultado:
            motivo = "a rede não desenhou nenhum dos rótulos solicitados neste campo"
        else:
            return resultado
        if espelho:
            habitual = cx
        elif task in ("cubero_hn","cads_558"):
            habitual = campos.cabeca_pescoco(ref, base, completo=True)
        elif task == "moose_lv":
            habitual = campos.caixa_ancoras(ref,{"heart":heart_ai},("heart",),70)
        else:
            habitual = None
        if habitual:
            habitual = campos.unir([habitual,c])
        if habitual and habitual != c:
            if log:
                log("%s: %s. Repetindo uma vez no campo anatômico habitual." % (task, motivo))
            try:
                repetido = uma_previsao(habitual,tabela,espelho,True)
            except ReprocessamentoSemMapa:
                if not resultado:
                    raise
                if log:
                    log("%s: campo amplo indisponível no cache; preservadas as ROIs do primeiro campo." % task)
                return resultado
            if separar:
                repetido = separar(repetido, habitual)
            if separar or faltantes:

                estaveis = {n:m for n,m in resultado.items() if n not in bordas}
                return dict(repetido, **estaveis)
            return repetido
        if log:
            log("%s: %s. A caixa já abrange o campo anatômico disponível." % (task,motivo))
        return resultado

    centro = campos.limites_fisicos(ref,base,"vertebrae_C2")
    if centro is None:
        centro = campos.limites_fisicos(ref,base,"skull")
    if centro is None:
        centro = campos.limites_fisicos(ref,base,"brain")
    meio = (centro[0][0] + centro[1][0])/2 if centro is not None else None
    if task == "cubero_hn":
        tab = {i:n for i,n in CUBERO.items() if n in alvos or any(n+s in alvos for s in ("_left","_right"))}
        recusadas = set()
        def separar_cubero(resultado, campo):
            separados = {}
            for nome, m in resultado.items():
                if nome not in BILATERAIS:
                    separados[nome] = m
                elif meio is None:
                    recusadas.update(n for n in (nome+"_left", nome+"_right") if n in alvos)
                else:
                    for lado, p in _dividir(m,ref,meio):
                        chave = nome+"_"+lado
                        if chave in alvos:
                            separados[chave] = p
                        elif chave in reservas:
                            guardar_reserva(chave, p, campo)
            return separados
        out = prever(cx, tab, separar=separar_cubero)
        out.update(opcionais)
        for nome in sorted(recusadas):
            recusar(nome)
    elif task == "cads_558":
        tab = {i:n for i,n in CADS558.items() if n in alvos or
               (n.startswith(("eye_anterior_","eye_posterior_")) and "eye_"+n.rsplit("_",1)[1] in alvos)}

        tab.pop(8,None)
        if avulsa:
            tab.pop(25,None)
            tab.pop(12,None)
            tab.pop(14,None)
        out = prever(cx, tab) if tab else {}
        espelhados = {}
        if "cochlea_left" in alvos:
            c = campos.caixa_de_grupo(ref, base, "cocleas")
            margem = campos.margem_do_grupo("cocleas") if c is not None else None
            espelhados.update(prever(c or cx,{9:"cochlea_left"},True,margem))
            out.pop("cochlea_left",None)
        if avulsa and {"eye_left","optic_nerve_left"} & alvos:
            c = campos.caixa_de_grupo(ref, base, "orbitas")
            margem = campos.margem_do_grupo("orbitas") if c is not None else None
            tab = {}
            if "eye_left" in alvos:
                tab[13] = "eye_anterior_left"
                tab[15] = "eye_posterior_left"
            if "optic_nerve_left" in alvos:
                tab[26] = "optic_nerve_left"
            espelhados.update(prever(c or cx,tab,True,margem))


        out.update(espelhados)
        out.update(opcionais)
        conferir = set(espelhados) | {"cochlea_right","cochlea_left","eye_anterior_right",
                                     "eye_posterior_right","optic_nerve_right"}
        recusadas = set()
        for nome in sorted(conferir & out.keys()):
            if meio is None or ((_ponto_x(ref,out[nome]) > meio) != nome.endswith("left")):
                destino = "eye_" + nome.rsplit("_",1)[1] if nome.startswith(("eye_anterior_","eye_posterior_")) else nome
                recusadas.add(destino)
                out.pop(nome)
        for nome in sorted(recusadas):
            if nome in ("eye_left", "eye_right"):
                lado = nome.rsplit("_",1)[1]
                out.pop("eye_anterior_"+lado, None)
                out.pop("eye_posterior_"+lado, None)
            if nome in alvos:
                recusar(nome)
        for lado in ("left","right"):
            partes = [out.pop(s+"_"+lado) for s in ("eye_anterior","eye_posterior") if s+"_"+lado in out]
            if len(partes) == 2:
                out["eye_"+lado] = _uniao_compacta(partes,forma)
    elif task == "moose_lv":

        resto = {2:"heart_atrium_left",3:"heart_atrium_right",13:"pulmonary_artery"}
        out = prever(cx,{1:"heart_myocardium",4:"heart_ventricle_left",5:"heart_ventricle_right",
                         **{i:n for i,n in resto.items() if n in alvos}})
        lv = out.get("heart_ventricle_left")
        rv = out.get("heart_ventricle_right")
        if lv is None or rv is None or _ponto_x(ref,lv) <= _ponto_x(ref,rv):
            for nome in ("heart_ventricle_left", "heart_ventricle_right", *resto.values()):
                out.pop(nome, None)
                if nome in alvos:
                    recusar(nome)
        elif "heart_myocardium" in out:
            # GUARDA: a rede separa a cavidade da parede. O ventrículo esquerdo entregue é o órgão inteiro.
            out["heart_ventricle_left"] = _uniao_compacta([lv, out["heart_myocardium"]], forma)
    else:
        tab = {i: nome for i, nome in CADS556.items() if nome in alvos}
        out = prever(cx, tab) if tab else {}
    ausentes = sorted(alvos.difference(out))
    if ausentes and log:
        log("%s: sem contorno nos campos processados para %s." % (task,", ".join(ausentes)))
    return {n:m for n,m in out.items() if n in alvos or n in reservas}

def pedidos(escolha, regioes):
    if escolha.get("modalidade","CT") != "CT":
        return {}
    regioes = set(regioes or ())
    prot = set(escolha.get("protocolos") or ())
    avulsas = set(escolha.get("tasks_marcadas") or ())
    chaves = escolha.get("tasks") or {}
    auto = normalizar_modo(escolha.get("modo")) == MODO_AUTO
    cp = ("cabeca_pescoco" in regioes if auto else bool(prot & {"cabeca_pescoco","cabeca_pescoco_simples"}))
    def hab(t, padrao):
        return chaves.get(t, padrao)
    retorno = {}
    # GUARDA: a mama direita não leva os ventrículos; sem destino, a rede deles não roda.
    mama = not auto and bool(prot & {"mama", "mama_esquerda"})
    for t, pres in (("cubero_hn",cp),("cads_558",cp),("moose_lv",mama),("cads_556_prostate","prostata" in prot)):
        if t == "cads_556_prostate" and auto:
            continue
        if t == "cads_556_prostate" and CAIXA_DA_VESICULA is None and t not in avulsas:
            continue
        if hab(t, pres) or (t in avulsas and chaves.get(t,True)):
            retorno[t] = bool(t in avulsas or (not pres and chaves.get(t)))

    if not auto and escolha.get(ombro.CHAVE):
        retorno[ombro.IDENT] = False
    return retorno


def buti_necessario(escolha, regioes, destinos_salvos=None):
    if escolha.get("anatomia_geral_full"):
        return True
    auto = normalizar_modo(escolha.get("modo")) == MODO_AUTO
    cp = ("cabeca_pescoco" in (regioes or ()) if auto or destinos_salvos is not None else
          bool(set(escolha.get("protocolos", ())) & {"cabeca_pescoco","cabeca_pescoco_simples"}))
    from radai_quiasma import CHAVE, DESTINOS, NERVOS
    destinos = set(DESTINOS) | (set() if cp else {"brain_brainstem"})
    if (escolha.get("tasks") or {}).get(CHAVE, 1):

        destinos.update(NERVOS)
    if destinos_salvos is not None and "cranio_ct" not in escolha.get("tasks_marcadas", ()):
        destinos.intersection_update(destinos_salvos)
    return bool(destinos.difference(escolha.get("oar_fora", ())))


def tem_encefalo(ref,cruas):
    """Mesmo piso de encéfalo já adotado na identificação de região do aplicativo."""
    import engine
    import radai_output
    base = radai_output.cruas_da_base(cruas)
    if not base or "brain" not in base:
        return False
    m = base.compacta("brain") if hasattr(base,"compacta") else base["brain"]
    return float(m.sum()) * math.prod(ref.GetSpacing())/1000 >= engine.VOLUME_MINIMO_DA_CABECA_CM3


class VentriculoPendente(dict):
    """Recebe o coração de radioterapia já construído; uma inferência serve aos dois conjuntos."""
    def __init__(self, ref, base, opcoes, progresso, avisar):
        super().__init__()
        self._pedido = (ref,base,opcoes,progresso,avisar)

    def opcoes_portateis(self):
        if self._pedido is None:
            return None
        opcoes = self._pedido[2]
        return {k: opcoes[k] for k in ("python_exe","dispositivo","avulsa","destinos") if k in opcoes}

    def erro_do_filho(self, motivo):
        if self._pedido is not None and self._pedido[4]:
            classe = motivo.get("classe") if isinstance(motivo, dict) else None
            texto = motivo.get("erro", "") if isinstance(motivo, dict) else str(motivo)
            if classe == "lateralidade_recusada":
                e = LateralidadeRecusada(motivo["roi"])
            elif classe == "inelegivel":
                e = AnatomiaAusente(texto)
            elif classe == "pacote_incompleto":
                e = PesoIncompleto(texto)
            else:
                e = RuntimeError(texto)
            self._pedido[4]("moose_lv", e)

    def aplicar(self, heart_ai):
        if self._pedido is None:
            return self
        ref,base,opcoes,progresso,avisar = self._pedido
        self._pedido = None
        task = "moose_lv"
        if progresso:
            progresso([task],"running")
        from radai_cache_tasks import ReprocessamentoSemMapa
        try:
            if heart_ai is None:
                raise AnatomiaAusente("O Heart_ai não foi construído nesta aquisição.")
            if callable(ref):
                ref = ref()
            if ref is None:
                raise RuntimeError("Falhou a leitura da TC de referência do Heart_ai.")
            self.update(contornar(task,ref,{"total_v3":base},heart_ai=heart_ai,ao_recusar=avisar,**opcoes))
        except (MemoryError,ReprocessamentoSemMapa):
            raise
        except Exception as erro:
            if opcoes.get("cancelado") and opcoes["cancelado"]():
                import engine
                raise engine.Cancelado() from erro
            if progresso:
                progresso([task],_estado_erro(erro))
            if avisar:
                avisar(task,erro)
            if opcoes.get("log"):
                opcoes["log"]("MOOSE VE: "+str(erro))
            return self
        if progresso:
            progresso([task],"completed" if self else "empty")
        return self


def executar_selecao(escolha, regioes, ref, cruas, *, device, python_exe=None, log=None, progresso=None,
                     cancelado=None, avisar=None, avulso_salvo=(), apenas_cache=None, destinos_salvos=None):
    """Rodar as fontes uma vez antes de montar as estruturas, no lote e no vigia."""
    from radai_cache_tasks import ReprocessamentoSemMapa
    if escolha.get("modalidade", "CT") != "CT":
        return []
    selecao = pedidos(escolha,regioes)
    from radai_fontes_v9 import CORACAO_COMPLETO, SO_DA_REDE_CARDIACA, PAROTIDAS_ANTIGAS, alvos_do_protocolo
    prot = escolha.get("protocolos") or ()
    auto = normalizar_modo(escolha.get("modo")) == MODO_AUTO
    salvos = alvos_do_protocolo(destinos_salvos or (), regioes, prot)
    for t in (salvos if destinos_salvos is not None else avulso_salvo):
        if t == "cads_556_prostate" and auto:
            continue
        if t in MODELOS and escolha.get("tasks",{}).get(t,True):
            selecao.setdefault(t, True)
    if log and CAIXA_DA_VESICULA is None and "prostata" in escolha.get("protocolos",()):
        if "cads_556_prostate" not in selecao:
            log("Próstata: a vesícula seminal requer a CADS 556 avulsa. A caixa rápida da pelve aguarda qualificação.")
        else:
            log("Vesícula seminal solicitada: CADS 556 em campo completo, com custo adicional de inferência.")
    fora = {PAROTIDAS_ANTIGAS.get(k, k) for k in escolha.get("oar_fora", ())}
    concluidas = []
    for t, avulsa in selecao.items():
        if apenas_cache is not None and not any(k == t or k.startswith(t+"_") for k in apenas_cache):
            continue
        if cancelado and cancelado():
            import engine
            raise engine.Cancelado()
        from radai_fontes_v9 import SUFIXOS, ELEITAS, PARTES_LARINGE
        cp = ("cabeca_pescoco" in regioes if auto
              else bool(set(prot) & {"cabeca_pescoco","cabeca_pescoco_simples"}))
        if escolha.get("anatomia_geral_full") or t == ombro.IDENT:
            alvos = set(estruturas(t))
        elif t in SUFIXOS:
            alvos = {k for k in estruturas(t) if k+"@"+SUFIXOS[t] not in fora} if avulsa else set()
            if cp:
                elegiveis = set(ELEITAS[t]) - fora
                if "cabeca_pescoco" not in prot:
                    elegiveis.difference_update(("inner_ear_left","inner_ear_right"))
                alvos.update(elegiveis)
                if t == "cads_558":
                    if "larynx" not in fora:
                        alvos.update(PARTES_LARINGE)

                    if escolha.get("tasks",{}).get("hnlnl",1) or any(
                            k not in fora for k in ("tmj_left","tmj_right")):
                        alvos.add("mandible")
        else:
            alvos = set(estruturas(t)) - fora
            if t == "moose_lv" and CORACAO_COMPLETO in (escolha.get("tasks_marcadas") or ()):
                alvos |= SO_DA_REDE_CARDIACA - fora
        if t == "cads_556_prostate":
            if ("prostata" not in prot
                    and "prostate" not in salvos.get(t, ())
                    and not escolha.get("anatomia_geral_full")):
                alvos.discard("prostate")
            if not escolha.get("anatomia_geral_full"):
                if {"seminal_vesicles", "SeminalVes_ai"} & fora:
                    alvos.discard("seminal_vesicle")
                if "ProstaticArea_ai" in fora:
                    alvos.discard("prostate")
        if not alvos:
            continue
        if (destinos_salvos is not None and t != ombro.IDENT and not escolha.get("anatomia_geral_full")
                and t not in escolha.get("tasks_marcadas", ())):
            if t == "cads_556_prostate":
                alvos.intersection_update(salvos.get(t, ()))
            else:
                alvos = salvos.get(t,set())
            if not alvos:
                continue
        opcoes = dict(python_exe=python_exe,dispositivo=device,log=log,cancelado=cancelado,
                      avulsa=avulsa or bool(escolha.get("anatomia_geral_full")),destinos=alvos)
        if t in SUFIXOS and (cp or destinos_salvos is not None):
            from radai_fontes_v9 import ORDEM_CP, ORDEM_CRANIO
            ordem = ORDEM_CP if cp or "cabeca_pescoco" in regioes else ORDEM_CRANIO
            opcoes["reservas"] = {k for k, fontes in ordem.items() if t in fontes and k not in fora
                                  and (destinos_salvos is None or k in destinos_salvos)} - alvos
        if t == "moose_lv":
            from radai_output import cruas_da_base
            cruas[t] = VentriculoPendente(ref,cruas_da_base(cruas),opcoes,progresso,avisar)

            continue
        if progresso:
            progresso([t],"running")
        try:
            mapas = contornar(t,ref,cruas,ao_recusar=avisar,**opcoes)
        except (MemoryError, ReprocessamentoSemMapa):
            raise
        except Exception as e:
            if cancelado and cancelado():
                import engine
                raise engine.Cancelado() from e
            if progresso:
                progresso([t],_estado_erro(e))
            if avisar:
                avisar(t,e)
            if log:
                log("%s: %s" % (t,e))
            continue
        cruas[t] = mapas
        if progresso:
            progresso([t],"completed" if mapas else "empty")
        concluidas.append(t)
    return concluidas


def assinaturas_usadas():
    import radai_cache_tasks as cache
    return cache.participacoes_v9()
