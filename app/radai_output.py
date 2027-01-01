# -*- coding: utf-8 -*-
import os
import time
import traceback
from radai_hnlnl import MUSCULOS_STUDY_AVANCADO

VERSAO_SAIDA = "2.0"
SEGMENTOS_HEPATICOS_CT = frozenset(f"liver_segment_{i}" for i in range(1, 9))


class SemContornoSelecionado(RuntimeError):
    """Nenhuma ROI pedida para este conjunto chegou à gravação."""


def filtro_study_modalidade(permitidos, unioes, modalidade):
    proibidas = {"iliopsoas_left", "iliopsoas_right"} if modalidade in ("MR", "RM", "MRI") else set()
    return (frozenset(set(permitidos) - proibidas),
            [dict(u, de=[k for k in u.get("de", ()) if k not in proibidas]) for u in unioes])


def niveis_no_study(modo, modalidade, protocolos=(), cervicais=None,
                   niveis_pedidos=False):
    import radai_modes as md
    if modo not in (md.MODO_PERSO, md.MODO_AUTO) or md._modalidade(modalidade) != "CT":
        return frozenset()
    if modo != md.MODO_AUTO and not (modo == md.MODO_PERSO and (
            niveis_pedidos or set(md.normalizar_protocolos(protocolos, "CT"))
            & {"cabeca_pescoco", "cabeca_pescoco_simples"})):
        return frozenset()
    import radai_hnlnl as hn
    if cervicais is None:
        return frozenset(hn.NIVEIS_STUDY)
    reconhecidos = set(hn.NIVEIS_STUDY) | {hn.nome_do_nivel(i, False) for i in hn.ROTULOS_DA_UNIAO}
    return frozenset(set(cervicais) & reconhecidos)


class UniaoDeCruas(object):

    def __init__(self, mapas):
        self._mapas = [m for m in mapas if m]

    def __iter__(self):
        vistos = set()
        for m in self._mapas:
            for k in m:
                if k not in vistos:
                    vistos.add(k)
                    yield k

    def keys(self):
        return list(self)

    def __len__(self):
        n = 0
        for _ in self:
            n += 1
        return n

    def __contains__(self, k):
        for m in self._mapas:
            if k in m:
                return True
        return False

    def __getitem__(self, k):
        for m in reversed(self._mapas):
            if k in m:
                return m[k]
        raise KeyError(k)


class _VistaDeRotulos(object):

    def __init__(self, pares):
        self._pares = dict(pares)
        self.lidos = set()

    def __iter__(self):
        return iter(sorted(self._pares))

    def keys(self):
        return sorted(self._pares)

    def __len__(self):
        return len(self._pares)

    def __contains__(self, k):
        return k in self._pares

    def espiar(self, chave):
        mapa, rotulo = self._pares[chave]
        return mapa.espiar(rotulo) if hasattr(mapa, "espiar") else mapa[rotulo]

    def __getitem__(self, k):
        mapa, rotulo = self._pares[k]
        self.lidos.add((id(mapa), rotulo))
        return mapa.compacta(rotulo) if hasattr(mapa, "compacta") else mapa[rotulo]


def rotulos_da_task_marcada(task, rotulos=None):
    from radai_neuro_rodar import CHAVES as DO_NEURO
    if task in DO_NEURO:

        return frozenset()
    import engine
    import radai_tasks
    import radai_names
    from radai_fontes_v9 import CORACAO_COMPLETO, DO_CORACAO_COMPLETO, FONTES, PAROTIDAS, QUIASMA, rotulos_avulsos
    if task == CORACAO_COMPLETO:
        return DO_CORACAO_COMPLETO
    if task in FONTES:
        return rotulos_avulsos(task, rotulos)
    if task == QUIASMA:
        from radai_quiasma import DESTINOS
        return frozenset(DESTINOS)
    if task == "lung_nodules":

        return frozenset(("lung_nodules",))
    if rotulos is None:
        tabela = (engine.TS_CLASS_MAP or {}).get(radai_tasks.nome_na_biblioteca(task)) or {}
        if tabela:
            rotulos = tabela.values()
        else:
            from radai_task_help import catalogo_publicado
            rotulos = catalogo_publicado()["classes"].get(task) or (
                k for k, origens in engine.TS_MAP.items()
                if radai_tasks.familia_da_task(task) in origens)
    chaves = {radai_names.canonico(r) for r in rotulos if r and r != "body"}
    if task == "head_glands_cavities":
        return frozenset(k + "@ts" if k in PAROTIDAS else k for k in chaves)
    return frozenset(chaves)




_CRANIO = frozenset("""
    brain skull eye_left eye_right eye_lens_left eye_lens_right optic_nerve_left
    optic_nerve_right optic_chiasm optic_tract_left optic_tract_right pituitary pituitary_stalk brain_brainstem spinal_cord auditory_canal_left
    auditory_canal_right
""".split())
_PESCOCO = frozenset("""
    parotid_gland_left parotid_gland_right submandibular_gland_left
    submandibular_gland_right thyroid_gland spinal_cord mandible larynx
    esophagus esophagus_cervical trachea lungs vertebrae_cervical tmj_left tmj_right
    cochlea_left cochlea_right lips oral_cavity
    pharyngeal_constrictor_superior pharyngeal_constrictor_middle
    pharyngeal_constrictor_inferior
""".split())
_PESCOCO_AVANCADO = frozenset(("inner_ear_left", "inner_ear_right"))
_TORAX = frozenset("""
    lung_left lung_right lungs heart esophagus esophagus_cervical trachea great_arteries great_veins
    breast_left breast_right spinal_cord vertebrae_thoracic
""".split())
_PAREDE_SBRT = frozenset("""
    Skin ChestWall_L ChestWall_R ribs_left ribs_right sternum costal_cartilages
""".split())
_ABDOME = frozenset("""
    liver spleen stomach pancreas gallbladder kidney_left kidney_right kidney_cyst_left
    kidney_cyst_right duodenum small_intestine colon bag_bowel_oar great_arteries
    great_veins vertebrae_lumbar spinal_cord cauda_equina
""".split())
_PELVE = frozenset("""
    small_intestine colon rectum bag_bowel_oar anus urinary_bladder prostate
    femur_oar_left femur_oar_right bone_pelvic iliac_crest_left iliac_crest_right
    cauda_equina vertebrae_lumbar
""".split())
_PELVE_RM = frozenset("""
    small_intestine colon urinary_bladder prostate sacrum bone_pelvic femur_oar_left femur_oar_right
""".split())
_COLUNA = frozenset("""
    vertebrae_cervical vertebrae_thoracic vertebrae_lumbar spinal_cord cauda_equina
""".split())
_COLUNA_TC = _COLUNA | frozenset("""
    sacrum trachea esophagus lung_left lung_right lungs heart great_arteries great_veins
    liver stomach pancreas duodenum small_intestine colon kidney_left kidney_right
""".split())
_MUSCULOS_ABDOMINAIS = frozenset(
    nome + "_" + lado for lado in ("left", "right") for nome in (
        "external_oblique", "internal_oblique", "psoas_major", "quadratus_lumborum",
        "rectus_abdominis"))
_MUSCULOS_TORACICOS = frozenset(
    nome + "_" + lado for lado in ("left", "right") for nome in (
        "pectoralis_major", "serratus_anterior", "latissimus_dorsi"))

DESTINOS_DOS_PROTOCOLOS = {
    "cranio": _CRANIO,
    "cabeca_pescoco_simples": (_CRANIO - {"skull", "auditory_canal_left", "auditory_canal_right"}) | _PESCOCO,
    "cabeca_pescoco": (_CRANIO - {"skull", "auditory_canal_left", "auditory_canal_right"}) | _PESCOCO | _PESCOCO_AVANCADO,
    "torax": _TORAX - {"breast_left", "breast_right", "esophagus_cervical"},
    "mama": (_TORAX - {"esophagus_cervical"}) | {"liver", "spleen", "stomach", "prv_da", "heart_ventricle_left"},
    "mama_direita": (_TORAX - {"esophagus_cervical"}) | {"liver", "stomach", "prv_da"},
    "mama_esquerda": (_TORAX - {"esophagus_cervical"}) | {"spleen", "stomach", "prv_da", "heart_ventricle_left"},
    "torax_mama": _TORAX,
    "sbrt_pulmao": _TORAX | _PAREDE_SBRT | {"liver"},
    "sbrt_figado": (_TORAX - {"breast_left", "breast_right", "trachea"}) | _PAREDE_SBRT | _ABDOME,
    "abdome": _ABDOME,
    "pelve": _PELVE,
    "prostata": _PELVE | {"seminal_vesicles"},
    "coluna": _COLUNA_TC,
    "coluna_rm": _COLUNA,
    "abdome_rm": _ABDOME - {"vertebrae_lumbar", "cauda_equina"},
    "pelve_rm": _PELVE_RM,
    "corpo_rm": _PELVE_RM | frozenset("""
        spinal_cord esophagus lung_left lung_right lungs heart liver spleen stomach pancreas gallbladder
        kidney_left kidney_right duodenum great_arteries great_veins
    """.split()),
    "anatomia_toracica": _TORAX,
}

VASOS_DAS_DRENAGENS = frozenset(("great_arteries", "great_veins"))
FEMORAIS_SEGUIDAS = "Na virilha, a artéria femoral foi seguida pela imagem, abaixo do que a rede marcou: conferir."

VASOS_DO_NODULO = frozenset(("lung_arteries", "lung_veins"))


_TAREFAS_DOS_DESTINOS = {
    "cabeca_pescoco_simples": {"hnlnl": None},
    "cabeca_pescoco": {"hnlnl": None, "headneck_muscles": MUSCULOS_STUDY_AVANCADO},
    "torax": {"lung_nodules": {"lung_nodules"}},
    "torax_mama": {"lung_nodules": {"lung_nodules"}},
    "sbrt_pulmao": {"lung_nodules": {"lung_nodules"}, "lung_vessels": VASOS_DO_NODULO},
    "sbrt_figado": {"liver_segments": SEGMENTOS_HEPATICOS_CT},
    "abdome": {"liver_segments": SEGMENTOS_HEPATICOS_CT, "abdominal_muscles": _MUSCULOS_ABDOMINAIS},
    "abdome_rm": {"liver_segments_mr": SEGMENTOS_HEPATICOS_CT},
    "coluna": {"vertebrae_body": {"vertebrae_body", "intervertebral_discs"}},
    "coluna_rm": {"vertebrae_mr": None},
    "anatomia_toracica": {
        "trunk_cavities": {"thoracic_cavity", "mediastinum", "pericardium"},
        "pleural_pericard_effusion": {"lung_pleural", "pleural_effusion", "pericardial_effusion"},
        "lung_vessels": {"lung_airways", "lung_airways_wall", "lung_arteries", "lung_veins"},
        "abdominal_muscles": _MUSCULOS_TORACICOS,
        "vertebrae_body": {"vertebrae_body", "intervertebral_discs"},
        "lung_nodules": {"lung_nodules"},
    },
}


def tem_drenagem(pelve=None, mama=()):
    """Se o pedido da série leva drenagem: a da mama, ou um perfil da pelve que não seja só o alvo."""
    return bool(mama) or bool((pelve or {}).get("perfil")) and pelve.get("drenagens", True)


def escopo_de_fabrica(modo, modalidade, protocolos=(), protocolos_3d=(), *,
                      marcadas=(), desligadas=(), full=False, proprio=False, regioes=(), so_achados=False):
    """None indica seleção livre, FULL ou AUTO multirregional."""
    import radai_modes as md
    if so_achados:
        return set().union(*(niveis_no_study(modo, modalidade, niveis_pedidos=True) if task == "hnlnl"
                             else rotulos_da_task_marcada(task) for task in marcadas))
    anatomia = set(regioes or ())
    if (modo == md.MODO_AUTO and modalidade == "CT" and "cabeca_pescoco" in anatomia
            and anatomia <= {"cabeca_pescoco","cranio"}):
        modo = md.MODO_PERSO
        protocolos, protocolos_3d = ("cabeca_pescoco_simples",), ()
    if md.normalizar_modo(modo) != md.MODO_PERSO or full or proprio:
        return None
    ids = set(md.normalizar_protocolos(protocolos, modalidade))
    ids.update(md.normalizar_protocolos_3d(protocolos_3d, modalidade))
    if not ids:
        return None
    if "sbrt" in ids:
        ids.update(("sbrt_pulmao", "sbrt_figado"))
    desligadas = set(desligadas)
    destinos = set()
    for cod in ids:
        destinos.update(DESTINOS_DOS_PROTOCOLOS.get(cod, ()))
        for task, rotulos in _TAREFAS_DOS_DESTINOS.get(cod, {}).items():
            if task in desligadas:
                continue
            if task == "hnlnl":
                import radai_hnlnl as hn
                destinos.update(hn.NOMES_DO_AUTOR[i] for i in hn.ROTULOS_DA_UNIAO)
                destinos.update(hn.nome_do_nivel(i, False) for i in hn.ROTULOS_DA_UNIAO)
            else:
                destinos.update(rotulos if rotulos is not None else rotulos_da_task_marcada(task))
    for task in set(marcadas) - desligadas:
        if task == "moose_ribs":
            from radai_study_modelos import COSTELAS
            destinos.update(COSTELAS)
        elif task == "jhu_rectum":
            destinos.add("rectum")
        elif task == "prv_da":
            destinos.add(task)
        elif task == "hnlnl":
            destinos.update(niveis_no_study(modo, modalidade, niveis_pedidos=True))
        elif task == "cranio_ct":
            destinos.update(("brain_brainstem", "optic_chiasm"))
        else:
            destinos.update(rotulos_da_task_marcada(task))
    if "moose_lv" in desligadas:
        from radai_fontes_v9 import ELEITAS
        destinos.difference_update(ELEITAS["moose_lv"])
    import radai_vertebras
    if radai_vertebras.PROTOCOLOS & ids:
        destinos = radai_vertebras.no_escopo(destinos)
        if "cranio_ct" in set(marcadas) - desligadas:

            destinos.add("brain")
    if "quiasma_hipofise" in desligadas:
        from radai_quiasma import SO_DAQUI
        destinos.difference_update(SO_DAQUI)
    if "cads_556_prostate" in desligadas:
        destinos.discard("seminal_vesicles")
    elif "prostata" in ids and "cads_556_prostate" not in marcadas:
        from radai_v9_motores import CAIXA_DA_VESICULA
        if CAIXA_DA_VESICULA is None:
            destinos.discard("seminal_vesicles")
    return destinos


def vocabulario_do_full(cruas, ts_map=None, log=None, figado_sbrt=False,
                        tasks_marcadas=(), avulsas=None, cp=False, full=False, cranio=False, extras=None,
                        destinos_proprios=()):
    import radai_sets
    import radai_names
    from radai_fontes_v9 import FONTES, incluir_fontes
    try:
        import radai_tasks as _rt
        _fam = _rt.familia_da_task
        bases_ct = _rt.BASES_CT
    except Exception:
        _fam = lambda t: t
        bases_ct = ()
    marcadas = set(tasks_marcadas or ())
    ordem_full = list(radai_sets.TASKS_DO_FULL)

    def _prioridade(task):
        f = _fam(task)
        if f in ("total", "total_mr"):
            return (0, bases_ct.index(task) if task in bases_ct else -1, task)
        if f in ordem_full:
            return (1 + ordem_full.index(f), task)
        return (99, task)

    grupos = {}
    for task in sorted((cruas or {}), key=_prioridade):
        if task in FONTES:
            continue
        mapa = cruas[task]
        figado = figado_sbrt and task == "liver_segments"
        if not mapa or not (task in marcadas or figado or radai_sets.task_do_full(task)):
            continue
        fam = _fam(task)
        base = fam in ("total", "total_mr")
        for rotulo in mapa:
            chave = radai_names.canonico(rotulo)
            if figado and task not in marcadas:
                if chave not in SEGMENTOS_HEPATICOS_CT:
                    continue
            elif task not in marcadas and not radai_sets.rotulo_vai_ao_full(task, rotulo):
                continue
            if base and chave == "heart":
                chave = radai_names.CHAVE_DO_CORACAO_DO_MODELO
            dono = (ts_map or {}).get(chave)
            declarada = not dono or fam in dono or task in dono
            grupos.setdefault(chave, []).append((declarada, task, (mapa, rotulo)))
    from radai_fontes_v9 import _tem_volume
    pares, reservas_ts = {}, {}
    for chave, candidatas in grupos.items():
        declaradas = [c for c in candidatas if c[0]]
        if len(candidatas) == 1 and declaradas:
            pares[chave] = candidatas[0][2]
            continue


        dono = (ts_map or {}).get(chave) or {}
        nomes = {n for rotulos in dono.values() for n in rotulos}
        reservas = [c for c in candidatas if not c[0] and (c[2][1] in nomes or c[1] in marcadas)]
        preferida = declaradas[0][1] if declaradas else next(iter(dono), None)
        for _, task, par in declaradas + reservas:
            if _tem_volume(par):
                pares[chave] = par
                if task != preferida:
                    reservas_ts[chave] = (preferida, task)
                break
    if full:
        from radai_fontes_v9 import ELEITAS
        destinos_proprios = set(destinos_proprios).union(*(ELEITAS[t] for t in ELEITAS if t in cruas))
    eleicoes = incluir_fontes(pares, cruas or {}, marcadas if avulsas is None else avulsas,
                             cp, cranio=cranio, extras=extras, destinos_proprios=destinos_proprios)
    vista = _VistaDeRotulos(pares)
    from radai_fontes_v9 import TS
    for chave, fontes_ts in reservas_ts.items():
        if chave not in eleicoes or eleicoes[chave] == (TS, TS):
            eleicoes[chave] = fontes_ts
    vista.eleicoes = eleicoes
    from radai_fontes_v9 import ORDEM_CP, ORDEM_CRANIO
    vista.destinos_com_reserva = set(ORDEM_CP if cp else ORDEM_CRANIO if cranio else ())
    return vista


def insumos_fora_do_full(cruas):
    import radai_sets
    pares = {}
    for task in sorted(cruas or {}):
        mapa = cruas[task]
        if not mapa or not radai_sets.task_do_full(task):
            continue
        for rotulo in mapa:
            if radai_sets.rotulo_vai_ao_full(task, rotulo):
                continue
            if radai_sets.rotulo_vai_ao_plugin(task, rotulo):
                continue
            pares["%s:%s" % (task, rotulo)] = (mapa, rotulo)
    return _VistaDeRotulos(pares)


def _organizar_fontes_full(vocab, cruas, extras, comparadores, study):
    """Uma anatomia por destino. As comparações têm seus próprios RTSTRUCTs."""
    retirar = {k for k in vocab if "@" in k}
    retirar.update(comparadores)
    copiar = {k: nome for k, nome in study.items() if "@" not in k and k not in comparadores}
    return retirar, {}, {}, copiar


def vista_do_plugin(task, mapa):
    import radai_sets
    import radai_names
    pares = {}
    for rotulo in (mapa or {}):
        if not radai_sets.rotulo_vai_ao_plugin(task, rotulo):
            continue
        chave = radai_names.canonico(rotulo)
        if chave not in pares:
            pares[chave] = (mapa, rotulo)
    return _VistaDeRotulos(pares)


from radai_pos_filho import no_executor_da_serie


class Saida(object):

    def __init__(self, engine, stage, destino, rs_name, tasks=(), versao="",
                 suavizar_mm=1.5, log=None, copiar=None, grade=None,
                 modalidade=None):
        self.engine = engine
        self.stage = str(stage)
        self.destino = str(destino)
        self.ausentes_no_rt = []
        self.rs_name = str(rs_name)
        self.tasks = tasks
        self.versao = str(versao)
        self.suavizar_mm = suavizar_mm
        self._log = log
        self._copiar = copiar
        self.conferir_promocao = None
        self._grade = grade
        self.modalidade = (str(modalidade).strip().upper()
                           if modalidade else None)
        self.gravados = []
        self.lados, self._da_coclea = [], {}
        self.comparadores_gravados = {}
        self.tamanhos_publicados = {}
        self._cabecalhos_rt = {}

    def mapa_de_rotulos(self, cruas, uid, pasta_serie=None, protocolos=(),
                        achados=()):
        import radai_rotulos
        _carregar = getattr(self.engine, "load_sitk", None)
        ref = getattr(self, "_img_lida", None)
        try:
            if _carregar is not None and ref is None:
                ref = _carregar(self.stage)
        except MemoryError:
            raise
        except Exception:
            ref = None
        alvo = radai_rotulos.gravar(pasta_serie or self.destino, uid, cruas,
                                    ref=ref, protocolos=protocolos,
                                    modalidade=self.modalidade or u"",
                                    achados=achados, versao=self.versao)
        self.log(u"estudo 3D: mapa de rotulos gravado em _RadAI (%s), sem "
                 u"RTSTRUCT; protocolos: %s"
                 % (os.path.basename(alvo),
                    u", ".join(protocolos) or u"nenhum"))
        return alvo

    def log(self, msg):
        if self._log:
            try:
                self._log(msg)
            except Exception:
                pass

    def _tracinho(self):
        try:
            for linha in traceback.format_exc().strip().splitlines():
                self.log("   " + linha)
        except Exception:
            pass

    def grade(self):
        if self._grade is None:
            lida = self.serie_lida()
            if lida is not None:
                self._grade = lida[0]
                return self._grade
            import radai_geom
            _carregar = getattr(self.engine, "load_sitk", None)
            if _carregar is None:
                import engine as _m
                _carregar = _m.load_sitk
            self._grade = radai_geom.Grade.de_sitk(_carregar(self.stage))
        return self._grade

    def serie_lida(self):
        if getattr(self, "_serie_lida", None) is None:
            self._serie_lida = False
            try:
                import radai_geom
                _carregar = getattr(self.engine, "load_sitk", None)
                if _carregar is None:
                    import engine as _m
                    _carregar = _m.load_sitk
                import SimpleITK as _sitk
                img = _carregar(self.stage)
                self._serie_lida = (radai_geom.Grade.de_sitk(img),
                                    _sitk.GetArrayViewFromImage(img))
                self._img_lida = img
            except MemoryError:
                raise
            except Exception:
                self._serie_lida = False
        return self._serie_lida or None

    def externo_da_serie(self):
        ext = getattr(self, "_externo", None)
        if ext is None:
            self._externo = False
            if self.modalidade == "CT":
                lida = self.serie_lida()
                if lida is not None:
                    t0 = time.time()
                    try:
                        import radai_skin
                        pronto = radai_skin.contorno_externo(
                            lida[1], lida[0], log=None, com_o_corpo=True)[1]
                        if pronto is not None:
                            self._externo = pronto
                            self.log(u"contorno externo da serie: calculado "
                                     u"uma vez para os conjuntos ao lado "
                                     u"(%.1f s)" % (time.time() - t0))
                    except MemoryError:
                        raise
                    except Exception as e:
                        self.log(u"contorno externo da serie: nao calculei "
                                 u"(%s) — cada conjunto calcula o seu"
                                 % type(e).__name__)
            ext = self._externo
        return ext if ext is not False else None

    def _alvo(self, infixo):
        nome = (self.rs_name.replace("RS_RadAI_", "RS_RadAI_" + infixo, 1)
                if self.rs_name.startswith("RS_RadAI_") else infixo + self.rs_name)
        return os.path.join(self.destino, nome)

    def _gravar_arquivo(self, rt_local, alvo):
        import radai_sets
        corrigir = getattr(self, "corrigir", None)
        if corrigir:
            rt_local = corrigir(rt_local, alvo, getattr(self, "a_publicar", None))
        esperado = os.path.getsize(rt_local)
        inicio = time.perf_counter()
        if self._copiar:
            if self.conferir_promocao:
                self.conferir_promocao()
            # GUARDA: no processo do acabamento quem grava é o dono da entrega, que pode ter trocado estruturas; vale o tamanho dele.
            gravado = self._copiar(rt_local, alvo)
            if type(gravado) is int:
                esperado = gravado
        else:
            import shutil
            parcial = radai_sets.nome_parcial(alvo)
            try:
                shutil.copy2(rt_local, parcial)
                radai_sets.conferir_tamanho(parcial, esperado)
                if self.conferir_promocao:
                    self.conferir_promocao()
                os.replace(parcial, alvo)
            finally:
                try:
                    if os.path.exists(parcial):
                        os.remove(parcial)
                except Exception:
                    pass

        import radai_records
        radai_sets.conferir_tamanho(alvo, esperado)
        self.tamanhos_publicados[os.path.abspath(alvo)] = esperado
        radai_records.medir_publicacao(rt_local, alvo, time.perf_counter() - inicio)

    def conjunto(self, cod, masks, origem_str, origem=None, derivar=False,
                 rotulo=None, suavizar_mm=None, observacoes=None,
                 construcoes=None, aneis_prontos=None):
        if not masks or not len(masks):
            return None
        import radai_sets
        try:
            proc = dict((k, origem_str) for k in masks)
            proc.update(origem or {})
            reg = radai_sets.POR_COD[cod]
            extra = {}
            if _aceita(self.engine.build_rtstruct, "cabecalhos_rt"):
                extra["cabecalhos_rt"] = self._cabecalhos_rt
            if self.modalidade:
                extra["modalidade"] = self.modalidade
            if observacoes:
                if _aceita(self.engine.build_rtstruct, "observacoes"):
                    extra["observacoes"] = dict(observacoes)
                else:
                    self.log("o motor instalado nao aceita a descricao por "
                             "ROI (observacoes): %s sai SEM ela no "
                             "ROIObservationDescription" % cod)
            if aneis_prontos and _aceita(self.engine.build_rtstruct, "aneis_prontos"):
                extra["aneis_prontos"] = aneis_prontos
            # GUARDA: so o que o conjunto declara conter deixa de alarmar.
            if construcoes and _aceita(self.engine.build_rtstruct,
                                       "construcoes"):
                extra["construcoes"] = dict(construcoes)
            _meta = None
            if _aceita(self.engine.build_rtstruct, "meta"):
                _meta = {}
                extra["meta"] = _meta
            if (not reg.get("cru", False)
                    and _aceita(self.engine.build_rtstruct, "serie")):
                _lida = self.serie_lida()
                if _lida is not None:
                    extra["serie"] = _lida
            if (not reg.get("cru", False)
                    and _aceita(self.engine.build_rtstruct, "externo")):
                _ext = self.externo_da_serie()
                if _ext is not None:
                    extra["externo"] = _ext
            _t_conj = time.time()
            rt, nomes = self.engine.build_rtstruct(
                self.stage, masks, tasks=self.tasks,
                versao_worker=self.versao + " " + reg["nome"],
                origem=proc, derivar=derivar, log=self._log,
                sufixo_do_conjunto=reg["sufixo"],
                suavizar_mm=(self.suavizar_mm if suavizar_mm is None
                             else suavizar_mm),
                cru=bool(reg.get("cru", False)),
                descontar=bool(reg.get("desconta", False)),
                rotulo=(rotulo or radai_sets.rotulo_dicom(cod)), **extra)
            _s_conj = time.time() - _t_conj
            alvo = self._alvo(reg["infixo"])
            try:
                self._gravar_arquivo(rt, alvo)
            finally:
                _apagar_temp_do_rs(rt, self.engine)
            self.gravados.append(cod)
            self.log("%s: %d estrutura(s) em %s"
                     % (reg["nome"], len(nomes), os.path.basename(alvo)))
            _et = list((_meta or {}).get("etapas") or [])
            if _et:
                try:
                    self.log(u"  %s em %.0f s, por passo: %s" % (
                        reg["nome"], _s_conj, u"; ".join(
                            u"%s %.1f s" % (n, s) for n, s in _et)))
                except Exception:
                    pass
            return alvo
        except Exception as e:
            self.log("nao consegui gravar o conjunto %s (%s) — o contorno "
                     "entregue nao foi afetado" % (cod, str(e)[:120]))
            self._tracinho()
            return None

    def totalsegmentator_cru(self, cruas):
        juntas = UniaoDeCruas([m for m in (cruas or {}).values() if m])
        if not len(juntas):
            return None
        return self.conjunto("ts", juntas, "ts", suavizar_mm=0.0)

    @no_executor_da_serie
    def full_e_oar(self, cruas, volume_hu=None, cads=None, cervicais=None,
                   torax=None, modo="auto", oar_fora=None, extras=None,
                   protocolo=None, protocolos=(), niveis_pedidos=False,
                   acabamento="padrao", anatomia_geral_full=False, tasks_marcadas=(),
                   snc=None, comparadores=None, snc_modelo="anatomy_synthseg", regioes=None,
                   arcos_costais_moose=True, reto_jhu=True, dispositivo_modelos="auto", python_modelos=None,
                   prv_da=True, fast_nivel=2, base_tc_mm="1.5", esforco=None,
                   protocolos_3d=(), tasks_explicitas=None, tasks_desligadas=(), vertebras_alvo=(), vertebras_so_marcadas=False,
                   so_achados=False, nao_saem=(), conferir_reto=None,
                   estudo=False, snc_nomes=None, mama_drenagens=(), neuro=None, com_vasos=False):
        opcoes = dict(locals())
        del opcoes["cruas"], opcoes["self"], opcoes["mama_drenagens"]
        if neuro and not any(len(m) for m in (cruas or {}).values() if m is not None):
            return self._entregar_neuro(neuro, modo, oar_fora, full=bool(anatomia_geral_full))
        if mama_drenagens and self.modalidade == "CT" and snc is None:
            opcoes["extras"] = self._drenagens_da_mama(cruas, mama_drenagens, extras)
        tem_protocolo = (opcoes.get("protocolos") or opcoes.get("protocolos_3d")
                         or opcoes.get("protocolo"))
        # GUARDA: o STUDY sai sempre; o FULL ligado é um arquivo a mais, também sem protocolo.
        if not opcoes.get("anatomia_geral_full") or (snc is not None and not tem_protocolo):
            try:
                return self._um_conjunto(cruas, **opcoes)
            except SemContornoSelecionado:
                if not neuro:
                    raise
                return self._entregar_neuro(neuro, modo, oar_fora)
        try:
            study = self._um_conjunto(cruas, **dict(opcoes, anatomia_geral_full=False))
        except SemContornoSelecionado as erro:
            if neuro:
                self._entregar_neuro(neuro, modo, oar_fora)
            self.log("STUDY sem contorno selecionado. Gravando os destinos do FULL.")
            completo = self._um_conjunto(cruas, **opcoes)
            completo["study_vazio"] = str(erro)
            return completo
        self.log("STUDY entregue. Iniciando acabamento das estruturas do FULL.")
        try:
            pronto = (study["oar"], self._nomes_do_study) if snc is None else None
            completo = self._um_conjunto(cruas, study_pronto=pronto, **opcoes)
        except (MemoryError, OSError, RuntimeError, ValueError) as erro:
            self.log("Aviso: o STUDY está disponível. FULL interrompido: " + motivo_do_erro(erro))
            study["parcial"] = {"conjunto": "full", "motivo": motivo_do_erro(erro)}
            return study
        study.update(full=completo["full"], estruturas_full=completo["estruturas_full"])
        if completo.get("parcial"):
            study["parcial"] = completo["parcial"]
        return study

    def _drenagens_da_mama(self, cruas, lados, extras):
        """Os níveis dos lados pedidos, uma vez por série, no mesmo caminho dos alvos da pelve. O que falha não impede a entrega do resto."""
        import radai_axila
        lados = radai_axila.normalizar(lados)
        self.informar_tarefa(radai_axila.ORIGEM, "running")
        inicio, prontas = time.time(), {}
        ficha = {"lados": list(lados), "faltou": {}, "avisos": {}, "tempos": [], "sem_ombro": False}
        try:
            if self.serie_lida() is None:
                raise RuntimeError("TC indisponível na grade original")
            prontas, ficha = radai_axila.processar(self._img_lida, cruas, lados, log=self.log)
        except self.engine.Cancelado:
            raise
        except Exception as erro:
            self._tracinho()
            ficha["faltou"] = dict.fromkeys(radai_axila.chaves(lados), motivo_do_erro(erro)[:120])
        for chave, motivo in ficha["faltou"].items():
            self.log("Drenagens da mama: %s_ai não saiu. %s" % (chave, motivo))
        self.log("Drenagens da mama: %d estrutura(s), %.0f s. Rascunho para revisão médica." % (len(prontas), time.time() - inicio))
        self.informar_tarefa(radai_axila.ORIGEM, "failed" if not prontas else "completed")
        self.drenagens_mama = ficha
        return radai_axila.juntar(extras, prontas, ficha)

    def _um_conjunto(self, cruas, volume_hu=None, cads=None, cervicais=None,
                   torax=None, modo="auto", oar_fora=None, extras=None,
                   protocolo=None, protocolos=(), niveis_pedidos=False,
                   acabamento="padrao", anatomia_geral_full=False, tasks_marcadas=(),
                   snc=None, comparadores=None, snc_modelo="anatomy_synthseg", regioes=None,
                   arcos_costais_moose=True, reto_jhu=True, dispositivo_modelos="auto", python_modelos=None,
                   prv_da=True, fast_nivel=2, base_tc_mm="1.5", esforco=None,
                   protocolos_3d=(), tasks_explicitas=None, tasks_desligadas=(), study_pronto=None, vertebras_alvo=(), vertebras_so_marcadas=False,
                   so_achados=False, nao_saem=(), conferir_reto=None,
                   estudo=False, snc_nomes=None, neuro=None, com_vasos=False):
        import radai_sets
        import radai_modes as md
        modo = normalizar_modo(modo)
        personalizado = modo == MODO_PERSO
        full = (personalizado or estudo) and bool(anatomia_geral_full)
        from radai_fast_config import nivel
        fast_nivel = nivel({"FAST_NIVEL": fast_nivel})
        esforco_tc = self.modalidade == "CT" and esforco is not None
        if esforco_tc:
            from radai_velocidade_tc import NIVEIS, normalizar_esforco
            esforco = normalizar_esforco(esforco)
            fast_nivel = NIVEIS[esforco][1]
        rapido = fast_nivel < 4 if esforco_tc else personalizado and acabamento == "fast" and fast_nivel != 4
        perfil_contornos = "fast" if rapido else "padrao"
        if not esforco_tc and modo == MODO_AUTO and self.modalidade == "CT" and fast_nivel != 4:
            perfil_contornos = "auto"
        marcadas = set(tasks_marcadas or ()) if personalizado else set()
        if isinstance(oar_fora, str):
            oar_fora = oar_fora.replace(";", ",").split(",")
        elif isinstance(oar_fora, (set, frozenset)):
            oar_fora = sorted(oar_fora, key=str)
        from radai_fontes_v9 import PAROTIDAS_ANTIGAS
        from radai_names import CHAVES_MUSCULOS_ANTIGOS
        nomes_salvos = (str(k).strip() for k in (oar_fora or ()))
        pedidas = (CHAVES_MUSCULOS_ANTIGOS.get(k, k) for k in nomes_salvos)
        oar_fora = list(dict.fromkeys(PAROTIDAS_ANTIGAS.get(k, k) for k in pedidas if k))
        if full:
            # GUARDA: o nódulo pulmonar desligado de propósito não volta pelo FULL.
            oar_fora = ["lung_nodules"] if "lung_nodules" in {*oar_fora, *(tasks_desligadas or ())} else []
        if snc is not None:
            return self._entregar_snc(snc, oar_fora, full, rapido, modo, snc_modelo, fast_nivel, snc_nomes)
        escopo = escopo_de_fabrica(modo, self.modalidade, protocolos, protocolos_3d,
            marcadas=marcadas if tasks_explicitas is None else tasks_explicitas,
            desligadas=tasks_desligadas, full=full, proprio=bool(protocolo), regioes=regioes, so_achados=so_achados)
        if so_achados:
            escopo |= set((extras or {}).get("pelve_c19", ()))
        elif com_vasos and escopo is not None:
            escopo |= VASOS_DAS_DRENAGENS
        import radai_vertebras
        vertebras_alvo = radai_vertebras.normalizar(vertebras_alvo)
        # GUARDA: nao_saem é regra do perfil, não escolha da pessoa: vale também no FULL, que ignora oar_fora.
        # GUARDA: o corte por região do AUTO é do STUDY; no FULL ele tiraria músculos e ossos da cabeça.
        fora_do_protocolo = exclusoes_do_contexto_study(
            MODO_PERSO if full else modo, self.modalidade, protocolos, regioes, full) | set(nao_saem)
        if "cads_556_prostate" in (tasks_desligadas or ()):
            fora_do_protocolo.add("seminal_vesicles")
        _unioes_proprias = []
        figado_sbrt = (modo == MODO_PERSO and self.modalidade == "CT"
                       and "sbrt_figado" in md.normalizar_protocolos(protocolos, "CT"))
        adicionais = niveis_no_study(modo, self.modalidade, protocolos,
                                     cervicais or {}, niveis_pedidos=niveis_pedidos)
        if "hnlnl" in (tasks_desligadas or ()):
            adicionais = frozenset()
        from radai_study_modelos import PRV_DA, COSTELAS
        if self.modalidade == "CT" and escopo is not None and "mama" in (protocolos or ()):
            from radai_fontes_v9 import ELEITAS
            adicionais |= ELEITAS["moose_lv"].intersection(escopo)
        if self.modalidade == "CT" and "moose_ribs" in marcadas:
            adicionais |= COSTELAS
            fora_do_protocolo.difference_update(COSTELAS)
        if self.modalidade == "CT" and "jhu_rectum" in marcadas:
            adicionais |= {"rectum"}
        for task in marcadas - {"moose_ribs", "jhu_rectum", PRV_DA}:
            adicionais |= rotulos_da_task_marcada(task, cruas.get(task) or ())
        if figado_sbrt:
            adicionais |= SEGMENTOS_HEPATICOS_CT
        if escopo is not None:
            adicionais |= escopo
        for_comparacao = {}
        for fonte, mapa in (comparadores or {}).items():
            if fonte == "ts" and mapa is True:
                mapa = self.engine.vista_com_indice_26_fundido(UniaoDeCruas(list(cruas.values())))
            if not mapa:
                continue
            for k in mapa:
                if str(k).lower() in {"body", "external"} or k in self.engine.INDICE_26:
                    continue
                chave = "%s:%s" % (fonte, k)
                if chave not in oar_fora and k not in oar_fora:
                    for_comparacao[chave] = (fonte, mapa, k)
        adicionais |= set(for_comparacao)
        pedidos_do_protocolo = set()
        if protocolo:
            permitidos, _tiradas, _unioes_proprias = permitidos_do_protocolo(
                protocolo, oar_fora, log=self.log)
            pedidos_do_protocolo.update(permitidos)


            fora_do_protocolo.difference_update(radai_sets.SO_NOS_SBRT.intersection(permitidos))
            fora_do_protocolo.difference_update({"esophagus_cervical"}.intersection(permitidos))
            if adicionais:
                permitidos_extras, _tiradas_extras = permitidos_do_oar(
                    oar_fora, engine=self.engine, adicionais=adicionais | set(_tiradas))
                permitidos = set(permitidos) | (permitidos_extras & adicionais)
                excluir = set(_tiradas) | adicionais
                _tiradas = [k for k in _tiradas_extras if k in excluir]
        else:
            permitidos, _tiradas = permitidos_do_oar(oar_fora, log=self.log,
                engine=self.engine, adicionais=adicionais)

        pedidos_pelve = (extras or {}).get("pelve_c19", ()) if personalizado or estudo else ()
        fora_do_protocolo |= fora_sem_protocolo(
            protocolos, protocolos_3d, marcadas if tasks_explicitas is None else tasks_explicitas,
            pedidos_do_protocolo.union(pedidos_pelve, *(u.get("de", ()) for u in _unioes_proprias)),
            modo=modo, modalidade=self.modalidade, full=full)
        extras_study = {"lung_nodules"} if not protocolo and "lung_nodules" in cruas else set()
        no_nodulo = getattr(cruas.get("lung_vessels"), "no_nodulo", None)
        vasos_no_nodulo = VASOS_DO_NODULO.intersection(cruas["lung_vessels"]) if no_nodulo and not protocolo else set()
        extras_study |= vasos_no_nodulo
        if self.modalidade == "MR" and not protocolo:
            import radai_names
            for task in ("liver_segments_mr", "liver_lesions_mr"):
                extras_study.update(radai_names.canonico(k) for k in (cruas.get(task) or {}))
        permitidos, _unioes_proprias = filtro_study_modalidade(
            (set(permitidos) | extras_study) - set(_tiradas) - set(oar_fora or ()) - fora_do_protocolo, _unioes_proprias, self.modalidade)
        if escopo is not None:
            permitidos = permitidos.intersection(escopo | set(for_comparacao) | vasos_no_nodulo)
        vertebras_so_marcadas = vertebras_so_marcadas and bool(vertebras_alvo) and not full
        if vertebras_so_marcadas:
            permitidos = radai_vertebras.so_as_marcadas(permitidos, vertebras_alvo) - set(oar_fora)

            for codigo in radai_vertebras.corpos(vertebras_alvo):
                corpo = radai_vertebras.chave(codigo + radai_vertebras.CORPO)
                if corpo in permitidos:
                    permitidos = permitidos - {corpo} | {radai_vertebras.chave(codigo)}
        _unioes_proprias = [u for u in _unioes_proprias
                            if "uniao:" + u["nome"] not in oar_fora]
        da_habilitada = (self.modalidade == "CT" and bool(prv_da)
                         and not {PRV_DA, "da_ai"}.intersection(k.casefold() for k in oar_fora)
                         and PRV_DA not in _tiradas)
        if not da_habilitada:
            permitidos = set(permitidos) - {PRV_DA}
            _unioes_proprias = [u for u in _unioes_proprias if PRV_DA not in u.get("de", ())]
        if protocolo:
            import radai_pelve
            import radai_axila
            ausentes = ((radai_pelve.CHAVES_PESSOAIS.keys() | set(radai_axila.chaves()))
                        - set((extras or {}).get("pelve_c19", ())) - set((extras or {}).get("drenagens_mama", ())))
            _unioes_proprias = [u for u in _unioes_proprias if not ausentes.intersection(u.get("de", ()))]
        sem_as_pecas = []
        com_o_neuro = [u for u in _unioes_proprias if any(str(k).startswith("neuro:") for k in u.get("de", ()))]
        com_o_neuro = (neuro or {}).get("unioes") or com_o_neuro
        if com_o_neuro:
            # GUARDA: no FULL elas vêm copiadas do STUDY. Refeitas aqui, sairiam sem as peças do NEURO RT.
            ja_tratadas = {u["nome"] for u in com_o_neuro}
            _unioes_proprias = [u for u in _unioes_proprias if u["nome"] not in ja_tratadas]
            if not full:
                prontas, sem_as_pecas = self._unioes_do_neuro(dict(neuro or {}, unioes=com_o_neuro))
                _unioes_proprias += prontas
        if not full and not permitidos and not _unioes_proprias:
            raise SemContornoSelecionado("Nenhuma estrutura selecionada para a entrega.")
        _nomes_proprios = radai_sets.nomes_proprios_em_vigor()
        t0 = time.time()
        try:
            engine = self.engine


            fontes_preset = {t for t in ("liver_segments", "vertebrae_mr")
                             if escopo is not None and t in cruas and
                             escopo.intersection(rotulos_da_task_marcada(t))}
            explicitas = set(marcadas if tasks_explicitas is None else tasks_explicitas)
            destino_proprio = set()
            if protocolo:
                from radai_fontes_v9 import SUFIXOS
                destino_proprio = set(permitidos) | _pecas_da_base(_unioes_proprias)
                fontes_preset.update(t for t in radai_sets.TASKS_INDIVIDUAIS
                                      if t in cruas and destino_proprio.intersection(
                                          rotulos_da_task_marcada(t, cruas[t])))
                explicitas.update(t for t,sufixo in SUFIXOS.items() if any(k.endswith("@"+sufixo) for k in destino_proprio))
            vocab = vocabulario_do_full(cruas, getattr(engine, "TS_MAP", {}),
                                        log=self._log, figado_sbrt=figado_sbrt,
                                        full=full, avulsas=explicitas, destinos_proprios=destino_proprio,
                                        extras=extras, cranio=("cranio" in (regioes or ()) or "cranio" in (protocolos or ())),
                                        cp=(bool(set(protocolos or ()) & {"cabeca_pescoco", "cabeca_pescoco_simples"}) or
                                            ((modo == MODO_AUTO or protocolo) and
                                             ("cabeca_pescoco" in (regioes or ()) or
                                              (not regioes and not protocolos and {"cads_558", "cubero_hn"}.intersection(cruas))))),
                                        tasks_marcadas=(set(cruas) if full else marcadas | fontes_preset))
            if full:
                excluir_fontes, notas_fontes, sufixos_fontes, copiar = _organizar_fontes_full(
                    vocab, cruas, extras, for_comparacao, study_pronto[1] if study_pronto else {})
                if study_pronto:
                    study_pronto = (study_pronto[0], copiar)
            if not len(vocab) and not for_comparacao and not extras:
                raise RuntimeError(
                    u"nenhuma estrutura das tasks que alimentam o FULL nesta "
                    u"serie (tasks: %s)" % u", ".join(sorted(cruas or {})))
            masks, origem = engine.curar(vocab, {"cads": dict(cads or {})},
                                         log=self._log)


            from radai_fontes_v9 import FONTES
            for task in set(cruas).intersection(FONTES):
                mapa = cruas[task]
                for chave, (fonte, rotulo) in vocab._pares.items():
                    if fonte is mapa:
                        origem[chave] = task
                        if chave in getattr(masks, "_novo", {}):
                            masks[chave] = vocab[chave]
            from radai_fontes_v9 import BUTI, QUIASMA, TS
            reservas_usadas = {}
            fontes_substituidas = {}
            nomes_fontes = dict(FONTES, cranio_ct="Buti")
            for chave, (preferida, usada) in vocab.eleicoes.items():
                if usada in (BUTI, QUIASMA):
                    origem[chave] = usada
                if usada != preferida:
                    if (usada not in FONTES and usada != BUTI and
                            origem.get(chave) not in (None, engine.FONTE_PADRAO)):

                        continue
                    if chave in getattr(masks, "_novo", {}):
                        masks[chave] = vocab[chave]
                    origem[chave] = usada if usada in FONTES or usada == BUTI else engine.FONTE_PADRAO
                    nota = "Fonte: %s. Reserva por ausência de volume de %s." % (
                        nomes_fontes.get(usada, usada), nomes_fontes.get(preferida, preferida))
                    reservas_usadas[chave] = nota
                    fontes_substituidas[chave] = preferida
                    self.log("%s: %s" % (chave, nota))
            masks, origem = _juntar_orgaos_dos_motores(masks, origem, extras,
                                                       self.log)
            grade = self.grade()
            avisos_da_coclea = self._da_coclea = {}
            _levar_nervos_ao_quiasma(masks, origem, extras)
            _soldar_via_optica(masks, grade.spacing, self.log)
            if self.modalidade == "CT" and ("cochlea_left" in masks or "cochlea_right" in masks) and self.serie_lida():
                _coclea_em_dois_cortes(masks, *self.serie_lida(), log=self.log)
                avisos_da_coclea = self._da_coclea = _coclea_no_osso(masks, *self.serie_lida(), log=self.log)
            if not da_habilitada and PRV_DA in masks:
                masks.pop(PRV_DA)
                origem.pop(PRV_DA, None)
            corpos_vertebrais = {} if full else radai_vertebras.recortar_corpos(masks, vertebras_alvo, grade.spacing)
            membros = _pecas_da_base(_unioes_proprias)
            da_explicita = da_habilitada and (PRV_DA in marcadas or PRV_DA in membros
                                              or PRV_DA in pedidos_do_protocolo)

            suporte_da = {"heart", "pericardium", "atrial_appendage_left"} if da_explicita else set()
            if full:
                catalogo = set(masks) | set(engine.COMPOSTOS) | set(engine.CONSTRUCOES_POR_SAIDA())
                catalogo.update(permitidos)
                catalogo.update(k for k in (cervicais or {}) if k.casefold() != "lnl_union")
                permitidos = (catalogo - set(oar_fora or ()) - set(_tiradas) - fora_do_protocolo)
                from radai_fontes_v9 import PARTES_LARINGE
                permitidos.difference_update(k for k in PARTES_LARINGE if origem.get(k) == "cads_558")
                if study_pronto:


                    permitidos.difference_update(study_pronto[1])
                    if "esophagus" in study_pronto[1] and "esophagus_cervical" not in study_pronto[1]:
                        # GUARDA: o FULL herda do STUDY o esofago inteiro; partir de novo sobreporia o Esophagus_C.
                        permitidos.discard("esophagus_cervical")
                    _unioes_proprias = [u for u in _unioes_proprias
                        if engine.PREFIXO_DA_UNIAO + u["nome"] not in study_pronto[1]]
                    membros = _pecas_da_base(_unioes_proprias)
            alvos_parotidas = None if full else set(permitidos) | membros
            vetos_parotidas = (engine.vetos_das_parotidas(vocab, origem, grade, alvos_parotidas)
                               if "cubero_hn" in cruas else {})
            from radai_v9_motores import VentriculoPendente
            ve = cruas.get("moose_lv")
            from radai_fontes_v9 import CORACAO_COMPLETO, ELEITAS, SO_DA_REDE_CARDIACA
            cardiacas = SO_DA_REDE_CARDIACA if CORACAO_COMPLETO in marcadas else ELEITAS["moose_lv"]
            ve_pedido = isinstance(ve,VentriculoPendente) and (
                full or bool(cardiacas.intersection(permitidos | membros)))
            extra_pre = {"para": set(permitidos) | membros | suporte_da}
            if ve_pedido:
                extra_pre["para"].add("heart")
            import radai_study_modelos
            enriquecimento = radai_study_modelos.aplicar(
                self, masks, origem, set(permitidos) | membros, regioes, grade,
                dispositivo_modelos, python_modelos, usar_arcos=arcos_costais_moose,
                usar_reto=reto_jhu and "jhu_rectum" not in (tasks_desligadas or ()),
                full=full, base_ts=cruas_da_base(cruas),
                marcadas=marcadas, conferir_reto=conferir_reto)
            vesiculas_jhu = enriquecimento.get("vesiculas_jhu")
            descricao_prostata = None
            protocolo_prostata = (personalizado or estudo) and self.modalidade == "CT" and (
                "prostata" in (protocolos or ()) or (protocolo and "prostate" in destino_proprio))
            if (protocolo_prostata
                    and "cads_556_prostate" not in (tasks_desligadas or ())
                    and ("prostate" in permitidos or "prostate" in membros or vesiculas_jhu is not None)):
                descricao_prostata = _unir_prostata_do_protocolo(engine, cruas, masks, origem, self.log, vocab)
                if descricao_prostata and origem.get("prostate") == "cads_556_prostate":
                    fontes_substituidas["prostate"] = TS
                elif (descricao_prostata and origem.get("prostate") == engine.FONTE_PADRAO and
                      ("cads_556_prostate" in self.tasks or "cads_556_prostate" in cruas or "cads_556_prostate" in marcadas)):
                    fontes_substituidas["prostate"] = "cads_556_prostate"
            if vesiculas_jhu is not None:
                extra_pre["para"].add("prostate")
            if enriquecimento["pelve_jhu"]:
                extra_pre["reto_pelvico_jhu"] = True
            if enriquecimento.get("vetos_costais"):
                extra_pre["vetos_costais"] = enriquecimento["vetos_costais"]
            if _aceita(engine.preparar_full, "cru"):
                extra_pre["cru"] = insumos_fora_do_full(cruas)
            else:
                self.log(u"o motor instalado nao aceita os insumos fora do "
                         u"FULL (cru): a parede toracica sai sem o recorte "
                         u"pelo mediastino")
            if torax is not None:
                if _aceita(engine.preparar_full, "torax"):
                    extra_pre["torax"] = torax
                else:
                    self.log(u"o motor instalado nao aceita o pedido do "
                             u"Estudo Torax (torax): a anatomia decide a "
                             u"parede toracica nesta serie")
            if (_aceita(engine.preparar_full, "protegidas")
                    and hasattr(engine, "protegidas_da_origem")):
                extra_pre["protegidas"] = engine.protegidas_da_origem(origem)
            if esforco_tc and _aceita(engine.preparar_full, "esforco"):
                extra_pre["esforco"] = esforco
            niveis_aqui = extra_pre["para"].intersection(cervicais or ())
            so_dos_niveis = (_pedir_o_que_os_niveis_leem(engine, masks, extra_pre)
                             if niveis_aqui else frozenset())
            masks, meta_pre = engine.preparar_full(
                masks, grade=grade, log=self._log, volume_hu=volume_hu,
                modalidade=self.modalidade, **extra_pre)
            # GUARDA: a soma é refeita das peças depois de alisar; a artéria seguida entra na ilíaca, e só quando a ilíaca não sai sozinha.
            seguidos = {k: m for k, m in ((extras or {}).get("vasos_seguidos") or {}).items()
                        if k in masks and k not in permitidos and k not in membros}
            if seguidos and "great_arteries" in masks:
                for chave, femoral in seguidos.items():
                    masks[chave] = engine._uniao_compacta((engine.MascaraCompacta.de(masks[chave]), femoral), femoral.shape)
                notas = meta_pre.setdefault("observacoes", {})
                notas["great_arteries"] = " ".join(filter(None, (notas.get("great_arteries"), FEMORAIS_SEGUIDAS)))
            if niveis_aqui:
                cervicais = _niveis_com_os_vizinhos(cervicais, masks, cruas, grade, self._log)
            for chave in so_dos_niveis.intersection(masks):
                del masks[chave]
            if ve_pedido:


                ve.aplicar(masks.get("heart"))
                for chave in sorted(cardiacas.intersection(ve)):
                    masks[chave] = ve[chave]
                    origem[chave] = "moose_lv"
                    if full and not (study_pronto and chave in study_pronto[1]):
                        permitidos.add(chave)
            if enriquecimento["tempos"]:
                meta_pre["tempos"] = enriquecimento["tempos"] + list(meta_pre.get("tempos") or ())
            origem = dict(origem or {})
            observacoes = dict(meta_pre.get("observacoes") or {})
            for k, texto in (*(enriquecimento.get("observacoes") or {}).items(), *((k, " ".join(t)) for k, t in avisos_da_coclea.items())):
                observacoes[k] = " ".join(filter(None, (observacoes.get(k), texto)))
            if descricao_prostata:
                observacoes["prostate"] = " ".join(filter(None, (observacoes.get("prostate"), descricao_prostata)))
            for k in origem:
                if origem[k] == "cubero_hn" and k not in reservas_usadas:
                    observacoes[k] = (str(observacoes.get(k) or "") + " Fonte: Cubero.").strip()
                elif origem[k] == "cads_556_prostate":
                    observacoes[k] = (str(observacoes.get(k) or "") + " Fonte: CADS 556.").strip()
            construcoes = dict(meta_pre.get("construcoes") or {})
            fora_regiao = dict(meta_pre.get("fora_do_oar_por_regiao") or {})
            if protocolo:
                # GUARDA: o protocolo proprio escolhe as estruturas; da regiao
                # so vale a que a anatomia exige (sem ela a estrutura e falsa).
                _exigidas = getattr(engine, "REGIAO_EXIGIDA_NO_OAR", None) or {}
                fora_regiao = dict((k, m) for k, m in fora_regiao.items()
                                   if k in _exigidas and k in permitidos)
            cranio_ou_avancado = personalizado and bool({"cabeca_pescoco", "cranio"} & set(protocolos or ()))
            if cranio_ou_avancado:
                extras_hn = set(engine.FORA_DO_OAR_NA_REGIAO.get("cabeca_pescoco", ()))
                if escopo is not None:
                    extras_hn.intersection_update(escopo)
                fora_regiao = {k: motivo for k, motivo in fora_regiao.items() if k not in extras_hn}
            if marcadas:
                obrigatorias = set(engine.REGIAO_EXIGIDA_NO_OAR) | set(
                    engine.FORA_DO_OAR_NA_MODALIDADE.get(self.modalidade, ()))


                manuais = (adicionais if escopo is None else set().union(
                    *(rotulos_da_task_marcada(t) for t in marcadas)))
                fora_regiao = {k: motivo for k, motivo in fora_regiao.items()
                               if k not in manuais or k in obrigatorias}
            if self.modalidade == "MR" and not full and not protocolo:
                regioes_mr = set(regioes or ())
                if not regioes_mr and grade is not None:
                    regioes_mr.update(engine.regioes_no_campo(masks, grade)[0])
                if "pelve" in regioes_mr and "abdome" not in regioes_mr:
                    if "spleen" in permitidos and "spleen" in masks:
                        fora_regiao["spleen"] = "RM de pelve sem campo abdominal identificado"
                        self.log("Spleen omitido do STUDY: RM pélvica sem campo abdominal identificado.")
            if com_vasos:

                fora_regiao = {k: motivo for k, motivo in fora_regiao.items() if k not in VASOS_DAS_DRENAGENS}
            if fora_regiao and not full:
                permitidos = frozenset(set(permitidos) - set(fora_regiao))


            sufixo_por_roi = {}
            fora_substituidas = {}
            if cervicais:
                try:
                    try:
                        import radai_hnlnl as _hn
                        _da_uniao = (_hn.NOME_DA_UNIAO,
                                     _hn.NOME_DA_UNIAO_NEUTRA)
                    except Exception:
                        _hn, _da_uniao = None, (u"LNL_UNION", u"LNL_Union")
                    for _n in cervicais:
                        if _n in _da_uniao or _n in PAROTIDAS_ANTIGAS or (_n not in permitidos and _n not in membros):
                            continue
                        masks[_n] = cervicais[_n]
                        origem[_n] = "hnlnl"
                        construcoes[_n] = {
                            "suavizar_mm": 0.0, "recortar_por": (),
                            "contem": ((u"Lvl_", u"LNL")
                                       if _n in _da_uniao else ()),
                            "descricao": u""}
                    try:
                        observacoes.update(
                            _hn.observacoes_dos_niveis(cervicais) or {})
                        import radai_vasos
                        _com_vaso = dict((_n, (cervicais[_n], _vs)) for _i, _vs in _hn.VASOS_POR_NIVEL.items()
                                         for _n in (_hn.nome_do_nivel(_i, True), _hn.nome_do_nivel(_i, False)) if _n in cervicais)
                        _com_vaso.update((_u, (cervicais[_u], _hn.VASOS_DO_PESCOCO)) for _u in _da_uniao if _u in cervicais)
                        for _n, _t in radai_vasos.nos_niveis(_com_vaso, meta_pre.get("faixas_dos_vasos") or {}, grade).items():
                            observacoes[_n] = u" ".join(filter(None, (observacoes.get(_n), _t)))
                    except Exception as e:
                        self.log(u"nao consegui montar a descricao dos niveis "
                                 u"(%s) — eles entram no FULL sem ela"
                                 % str(e)[:120])
                    self.log(u"FULL: +%d nivel(is) cervical(is)"
                             % len(cervicais))
                    _ivb = dict((_k, cervicais[_k]) for _k in getattr(
                        _hn, "CLAVICULA_DO_IVB", {}) if _k in cervicais)
                    for _k in set(_ivb).intersection(construcoes):
                        construcoes[_k]["acabamento"] = _hn.acabamento_do_ivb
                    for _k in set(_hn.NOMES_DO_IB).intersection(construcoes):
                        construcoes[_k]["acabamento"] = _hn.acabamento_do_ib(cervicais)
                    for _u in _da_uniao:
                        if _u in construcoes:
                            construcoes[_u]["acabamento"] = (
                                _hn.acabamento_da_uniao_sem_a_clavicula(
                                    _ivb, descricao_original=observacoes.get(_u),
                                    descontar_escalenos=not (
                                        (modo == MODO_AUTO or {"cabeca_pescoco", "cabeca_pescoco_simples"}.intersection(protocolos or ()))
                                        and "headneck_muscles" not in explicitas)))
                            _m, _d, _i = construcoes[_u]["acabamento"](
                                _u, masks[_u], masks, grade, log=self.log)
                            if _m is not None:
                                masks[_u] = _m
                            if _d:
                                observacoes[_u] = _d
                    # GUARDA: estudo MARCADO pela regua (a uniao desce alem
                    # do pescoco) nao leva a uniao ao OAR.
                    _ext = getattr(cervicais, "extensao", None) or {}
                    if _ext and not _ext.get("ok", True):
                        for _u in _da_uniao:
                            if _u in cervicais:
                                fora_substituidas[_u] = (
                                    u"estudo marcado pela regua dos niveis: "
                                    u"%s" % _ext.get("motivo", u"?"))
                    if fora_substituidas:
                        permitidos = frozenset(
                            set(permitidos) - set(fora_substituidas))
                except MemoryError:
                    raise
                except Exception as e:
                    self.log(u"nao consegui juntar os niveis cervicais ao "
                             u"FULL (%s)" % str(e)[:120])
                    self._tracinho()
            permitidos_full = set(permitidos)
            from radai_fontes_v9 import PAROTIDAS
            for k in PAROTIDAS:
                if k + "@ts" in masks:
                    sufixo_por_roi[k + "@ts"] = "_ts"
                    observacoes[k + "@ts"] = u"Parótida do TotalSegmentator para comparação."
            if full:
                permitidos = permitidos_full | (set(cervicais or {}) - set(oar_fora) - set(_tiradas))
                permitidos.difference_update(PAROTIDAS_ANTIGAS)
                permitidos.difference_update(("LNL_UNION", "LNL_Union"))
            if full:
                permitidos.update(k for k in (extras or {}).get("alvos", {}) if k not in oar_fora)
                if study_pronto:
                    permitidos.difference_update(study_pronto[1])
                    if "esophagus" in study_pronto[1] and "esophagus_cervical" not in study_pronto[1]:
                        # GUARDA: o FULL herda do STUDY o esofago inteiro; partir de novo sobreporia o Esophagus_C.
                        permitidos.discard("esophagus_cervical")
                permitidos.difference_update(excluir_fontes)
                observacoes.update(notas_fontes)
                sufixo_por_roi.update(sufixos_fontes)
            if not full:
                pelve_c19 = set((extras or {}).get("pelve_c19", ())) - set(oar_fora or ()) - fora_do_protocolo
                if pelve_c19:
                    if protocolo:
                        da_tela = pelve_c19.intersection((extras or {}).get("pelve_da_tela", ()))
                        pelve_c19.intersection_update(set(permitidos) | membros | da_tela)
                        permitidos = set(permitidos) | da_tela
                    else:
                        permitidos = set(permitidos) | pelve_c19
                    sufixo_por_roi.update({k: "_ai" for k in pelve_c19})

                da_mama = set((extras or {}).get("drenagens_mama", ())) - set(oar_fora or ())
                permitidos = set(permitidos) | (set() if protocolo else da_mama)
                sufixo_por_roi.update(dict.fromkeys(da_mama, "_ai"))
            _juntar_alvos_dos_motores(masks, origem, construcoes,
                                      observacoes, extras, set(permitidos) | membros,
                                      self.log)
            sem_corpo = {}
            for codigo in radai_vertebras.corpos(() if full else vertebras_alvo):
                inteira, corpo = radai_vertebras.chave(codigo), radai_vertebras.chave(codigo + radai_vertebras.CORPO)
                if inteira not in permitidos:
                    continue
                if codigo not in corpos_vertebrais:
                    if inteira in masks:
                        sem_corpo[inteira] = u"Vértebra marcada como alvo no pedido. O corpo não foi separado nesta série: ela saiu inteira."
                    vertebras_alvo = [codigo if c == codigo + radai_vertebras.CORPO else c for c in vertebras_alvo]
                    continue
                permitidos = set(permitidos) - {inteira}
                if corpo not in (oar_fora or ()):
                    permitidos.add(corpo)
                    masks[corpo], origem[corpo] = corpos_vertebrais[codigo], "vertebrae_body"
                    construcoes[corpo] = {"suavizar_mm": 1.5, "recortar_por": (), "contem": (), "descricao": u""}
            for chave, nota in reservas_usadas.items():
                observacoes[chave] = " ".join(filter(None, (observacoes.get(chave), nota)))
            usar_vesiculas_jhu = vesiculas_jhu is not None and "seminal_vesicles" in (set(permitidos) | membros)
            if fora_regiao and not full:


                opcoes_plano = {"reto_pelvico_jhu": True} if enriquecimento["pelve_jhu"] else {}
                uteis = engine.plano_de_rotulos(set(permitidos) | membros | suporte_da,
                                                set(masks), **opcoes_plano)
                if usar_vesiculas_jhu:
                    uteis.add("prostate")
                masks = {k: masks[k] for k in uteis if k in masks}
                construcoes = {k: v for k, v in construcoes.items() if k in masks}
            reg = radai_sets.POR_COD["full"]
            extra = {"vetos_parotidas": vetos_parotidas} if vetos_parotidas else {}
            if vertebras_so_marcadas or (escopo is not None and radai_vertebras.PROTOCOLOS.intersection(protocolos or ())):
                extra["cores_por_roi"] = radai_vertebras.cores(vertebras_alvo)
                observacoes.update({**radai_vertebras.observacoes(vertebras_alvo), **sem_corpo})
            if no_nodulo:
                from radai_lung_vasos import observacao
                observacoes.update({k: observacao(k) for k in VASOS_DO_NODULO | {"lung_airways", "lung_airways_wall"}})
                if no_nodulo["aneis"] and _aceita(engine.build_rtstruct, "aneis_prontos"):
                    extra["aneis_prontos"] = no_nodulo["aneis"]
            if usar_vesiculas_jhu and _aceita(engine.build_rtstruct, "vesiculas_jhu"):
                extra["vesiculas_jhu"] = vesiculas_jhu
            if enriquecimento["limites"]:
                extra["limites_intestinais"] = enriquecimento["limites"]
                if "sobreposicao_reto_jhu" in enriquecimento:
                    extra["sobreposicao_reto_jhu"] = enriquecimento["sobreposicao_reto_jhu"]
            if enriquecimento.get("pelve_terminal"):
                extra["pelve_terminal"] = enriquecimento["pelve_terminal"]
            if enriquecimento.get("vetos_costais"):
                extra["vetos_costais"] = enriquecimento["vetos_costais"]
            if _aceita(self.engine.build_rtstruct, "cabecalhos_rt"):
                extra["cabecalhos_rt"] = self._cabecalhos_rt
            if self.modalidade:
                extra["modalidade"] = self.modalidade
            meta = {"devolver_mascaras": bool(
                getattr(self, "devolver_mascaras", False))}
            permitidos = set(permitidos) - {PRV_DA}
            entregar_da = da_habilitada and radai_study_modelos.entregar_da(
                protocolo, "heart" in permitidos, PRV_DA in pedidos_do_protocolo, PRV_DA in marcadas)
            if entregar_da and not (study_pronto and PRV_DA in study_pronto[1]):
                permitidos.add(PRV_DA)
            da_no_rt = da_habilitada and (PRV_DA in permitidos or PRV_DA in membros)

            estudo_cardiaco = (self.modalidade == "CT" and "heart" in set(permitidos) | membros
                               and not getattr(self, "estudo_cardiaco_gravado", False))
            if da_no_rt or estudo_cardiaco:
                extra["prv_da_apos_heart"] = radai_study_modelos.preparar_prv_da(
                    self, dispositivo_modelos, python_modelos, enriquecimento, meta, entregar=da_no_rt)
            if meta_pre.get("derivadas") is not None:
                meta["derivadas"] = dict(meta_pre["derivadas"])
            if sufixo_por_roi:
                meta["sufixo_por_roi"] = dict(sufixo_por_roi)
            self.meta_do_full = meta
            if enriquecimento["detalhes"]:
                meta["modelos_study"] = enriquecimento["detalhes"]
            self.rotulos_para_cache = vocab.lidos | getattr(extra_pre.get("cru"), "lidos", set())
            base_ts = cruas_da_base(cruas)
            from radai_juncao import MEDULA, OSSOS
            if (MEDULA in set(permitidos) | membros and MEDULA in masks and base_ts is not None
                    and _aceita(engine.build_rtstruct, "ossos_juncao")):
                de_onde = ossos_da_medula(self.modalidade, cruas)

                vazia = engine.MascaraCompacta(masks[MEDULA].shape, None, None)
                extra["ossos_juncao"] = [engine.MascaraCompacta.de(de_onde[k]) if k in de_onde else vazia for k in OSSOS]
                self.rotulos_para_cache.update((id(de_onde), k) for k in OSSOS if k in de_onde)
            if base_ts is not None and "moose_ribs" in enriquecimento["detalhes"]:
                self.rotulos_para_cache.update((id(base_ts), k) for k in base_ts
                    if k in radai_study_modelos.COSTELAS or k.startswith("vertebrae_T"))
            if base_ts is not None and enriquecimento["limites"]:
                self.rotulos_para_cache.update((id(base_ts), k) for k in
                    ("colon", "small_intestine", "small_bowel", "hip_left", "hip_right") if k in base_ts)
            meta["nao_sairam"] = list(meta_pre.get("nao_sairam") or [])
            meta["faltou"] = dict(meta_pre.get("faltou") or {})
            meta["tempos_pre"] = list(meta_pre.get("tempos") or [])
            meta["regras_de_gravacao"] = list(
                meta_pre.get("regras_de_gravacao") or [])
            for _nome, _cm3, _d in list(getattr(cervicais, "ilhas", None)
                                        or []):
                meta["regras_de_gravacao"].append({
                    "regra": u"NIV ilhas dos niveis cervicais",
                    "nome": _nome, "cm3": _cm3, "inteira": False,
                    "motivo": u"ilha a %.0f mm do corpo principal" % _d})
            meta["ilhas_em_revisao"] = list(
                meta_pre.get("ilhas_em_revisao") or [])
            if (meta_pre.get("externo") is not None
                    and _aceita(engine.build_rtstruct, "externo")):
                extra["externo"] = meta_pre["externo"]
            if meta_pre.get("externo") is not None:
                self._externo = meta_pre["externo"]
            if _aceita(engine.build_rtstruct, "serie"):
                _lida = self.serie_lida()
                if _lida is not None:
                    extra["serie"] = _lida
            t_full = time.time()
            if _aceita(engine.build_rtstruct, "adiar"):
                extra["adiar"] = True
            if fast_nivel != 2:
                extra["fast_nivel"] = fast_nivel
            if esforco_tc:
                meta.update(esforco=esforco, rede_tc_mm=base_tc_mm)
                if esforco in ("alto", "extra"):
                    extra["esforco_vertices"] = esforco
                if esforco == "ultra":
                    extra["detalhe_ultra"] = True
            preparo, nomes_full = engine.build_rtstruct(
                self.stage, masks, tasks=self.tasks,
                versao_worker=self.versao + " " + reg["nome"],
                origem=origem, derivar=True, log=self._log,
                sufixo_do_conjunto=reg["sufixo"],
                suavizar_mm=self.suavizar_mm,
                cru=bool(reg.get("cru", False)),
                descontar=bool(reg.get("desconta", False)),
                rotulo=radai_sets.rotulo_dicom(reg["cod"]),
                observacoes=observacoes,
                construcoes=construcoes, comparadores=for_comparacao,
                exigir_grade=True,
                selecao=permitidos, gravar=set(permitidos) | membros,
                compostos_inteiros=rapido and fast_nivel <= 2, perfil_contornos=perfil_contornos,
                meta=meta, **extra)
            if da_explicita and meta.get("prv_da_sem_heart"):
                msg = "PRV_DA solicitado sem Heart_ai válido nesta TC: o traçado precisa do coração e do pericárdio."
                enriquecimento["avisos"].append(msg)
                self.log("Aviso: " + msg)
            del masks
            nomes_estacao = {"nomes": _nomes_proprios, "unioes": _unioes_proprias}
            rt = None
            fora = []
            self.informar_tarefa("__pos", "completed")
            self.informar_tarefa("__gravar", "running")
            inicio_gravacao = time.time()
            meta_oar = {"versao_worker": self.versao + " RadAI_STUDY"}
            chaves_de_comparacao = set(for_comparacao)
            try:
                # GUARDA: cada comparador sai em RTSTRUCT próprio, gravado do mesmo preparo antes do arquivo principal.
                if chaves_de_comparacao and not study_pronto:
                    self.comparadores_gravados = self._gravar_comparadores(
                        preparo, for_comparacao, set(nomes_full) & set(permitidos))
                if full:
                    rt, gravadas = preparo.gravar(chaves=set(permitidos) - chaves_de_comparacao, **nomes_estacao)
                    if study_pronto:
                        gravadas = self._completar_com_study(rt, gravadas, *study_pronto)
                else:
                    rt, gravadas, fora = engine.selecionar_do_full(
                        preparo, nomes_full, set(permitidos) - chaves_de_comparacao, log=self._log,
                        meta=meta_oar, **nomes_estacao)
                if not gravadas:
                    raise SemContornoSelecionado("Nenhuma estrutura selecionada gerou contorno válido.")
                cod = "full" if full else "oar"
                destino = self._alvo(radai_sets.POR_COD[cod]["infixo"])
                if neuro:
                    gravadas = self._somar_neuro(rt, gravadas, neuro)
                self._origem_das_estruturas = origem
                gravadas = self._publicar_entrega(rt, destino, gravadas)
                self.nomes_da_entrega = {"chaves": dict(gravadas), "origem": {k: str(origem[k]) for k in gravadas if origem.get(k)}}
                if not full:
                    self.rois_do_study = frozenset(gravadas)
                    self._nomes_do_study = dict(gravadas)
                self.gravados.append(cod)
                import radai_estudo_cardiaco
                radai_estudo_cardiaco.entregar(self, rt)
            finally:
                if not full and rt:
                    _apagar_temp_do_oar(rt, engine)
                preparo.liberar()
                _apagar_temp_do_rs(preparo.caminho, engine)
            rotulo = "FULL" if full else "STUDY"
            segundos = time.time() - t0
            tempos = list(meta_pre.get("tempos") or ()) + list(meta.get("tempos_modelos_finais") or ())
            tempos.append(("montagem e gravação de " + rotulo, time.time() - inicio_gravacao))
            etapas = [{"etapa": nome, "segundos": round(float(seg), 1),
                       PARTE_DE: PAI_DOS_PASSOS} for nome, seg in tempos + list(
                           meta_oar.get("etapas") or meta.get("etapas") or ())]
            meta["etapas"] = etapas

            retiradas = {k for k, n in meta.get("descartadas", ())}
            esperadas = ((set(nomes_full) | (adicionais & set(vocab)) | retiradas |
                          pedidos_do_protocolo) & set(permitidos)) - chaves_de_comparacao
            if vertebras_so_marcadas:
                esperadas.update(set(radai_vertebras.chaves(vertebras_alvo)) & set(permitidos))
            if not full and escopo is not None:
                esperadas.update((vocab.destinos_com_reserva | set(radai_vertebras.chaves(vertebras_alvo)))
                                 & set(permitidos) & (set(escopo) | {radai_vertebras.chave(c + radai_vertebras.CORPO) for c in corpos_vertebrais}))
            faltantes = sorted(esperadas - set(gravadas) - set(self.ausentes_no_rt))
            if protocolo or sem_as_pecas:
                faltantes += [str(u["nome"]) for u in _unioes_proprias
                              if (engine.PREFIXO_DA_VAZIA if u.get("vazia") else engine.PREFIXO_DA_UNIAO)
                              + u["nome"] not in gravadas]
                faltantes = [f for f in faltantes if f not in {n for n, _falta in sem_as_pecas}] + _com_a_falta(sem_as_pecas)
            parcial = None
            if faltantes:
                motivos = dict(meta_pre.get("saiu_pela_regra") or {})
                faltas_de_construcao = dict(meta_pre.get("nao_sairam") or ())
                for c in engine.CONSTRUCOES:
                    if c["cod"] in faltas_de_construcao:
                        for chave in c["saidas"]:
                            motivos.setdefault(chave, faltas_de_construcao[c["cod"]])
                detalhes = [k + (" (" + motivos[k] + ")" if k in motivos else "")
                            for k in sorted(set(faltantes))]
                self.log("Revisão anatômica: ROI sem contorno válido: " + ", ".join(detalhes))
            falhas = list(enriquecimento.get("falhas") or ())
            if self.ausentes_no_rt:
                falhas.append("O gravador não incluiu as ROIs declaradas: " + ", ".join(self.ausentes_no_rt))
            if falhas:
                parcial = {"conjunto": cod, "motivo": " ".join(falhas)}
            fontes_recuperadas = set()
            selecionadas = set(permitidos) if protocolo else set(escopo or ()) & set(permitidos)
            if selecionadas and selecionadas.issubset(gravadas) and not parcial and not faltantes:
                for chave in fontes_substituidas.keys() & gravadas.keys():
                    preferida = fontes_substituidas[chave]
                    if preferida == TS:
                        fontes_recuperadas.update(getattr(engine, "TS_MAP", {}).get(chave, {}))
                    else:
                        fontes_recuperadas.add(preferida)
            self.log("%s: %d ROI(s), %.1f s" % (rotulo, len(gravadas), segundos))
            return {"oar": None if full else destino, "drenagens_mama": getattr(self, "drenagens_mama", None), "full": destino if full else None,
                    "estruturas": sorted(gravadas.values()),
                    "estruturas_full": sorted(gravadas.values()) if full else [],
                    "fora": list(fora), "segundos": segundos, "tempos": tempos,
                    "etapas": etapas, "modo": modo, "entregue": destino, "study_vazio": None,
                    "oar_fora": list(_tiradas), "oar_fora_por_regiao": dict(fora_regiao, **fora_substituidas),
                    "oar_fora_por_substituicao": dict(fora_substituidas), "parcial": parcial,
                    "rois_sem_contorno": sorted(set(faltantes)),
                    "recuperadas_por_fonte": sorted(fontes_substituidas.keys() & gravadas.keys()),
                    "tarefas_recuperadas": sorted(fontes_recuperadas),
                    "comparadores": dict(self.comparadores_gravados)}
        except Exception as exc:
            self.log("Falha ao entregar RTSTRUCT: " + motivo_do_erro(exc)[:200])
            raise

    def informar_tarefa(self, nome, estado):
        callback = getattr(self, "ao_progresso", None)
        if callback:
            callback(nome, estado)

    def _gravar_comparadores(self, preparo, for_comparacao, preparadas):
        import shutil
        import tempfile
        import radai_sets
        engine = self.engine
        por_fonte = {}
        for chave, (fonte, _mapa, _nome) in for_comparacao.items():
            if chave in preparadas:
                por_fonte.setdefault(fonte, set()).add(chave)
        feitos = {}
        for fonte in sorted(por_fonte):
            reg = radai_sets.POR_COD.get(fonte)
            if reg is None or fonte in self.gravados:
                continue
            pasta = tempfile.mkdtemp(prefix=engine.PREFIXO_TEMP_DO_OAR)
            temporario = os.path.join(pasta, "RS.dcm")
            try:
                inicio = time.time()
                gravadas, _etapas = preparo.gravar_selecao(
                    set(por_fonte[fonte]), temporario, self.versao + " " + reg["nome"])
                if not gravadas:
                    self.log("Comparação %s: nenhuma estrutura gerou contorno válido." % reg["rotulo_curto"])
                    continue
                rotular_rtstruct(temporario, radai_sets.rotulo_dicom(fonte),
                                 "RadAI " + reg["rotulo_curto"], 902 + len(feitos), engine)
                alvo = self._alvo(reg["infixo"])
                ausentes_antes = list(getattr(self, "ausentes_no_rt", []) or [])
                gravadas = self._publicar_entrega(temporario, alvo, dict(gravadas))
                self.ausentes_no_rt = ausentes_antes
                feitos[fonte] = {"arquivo": alvo, "estruturas": sorted(gravadas.values())}
                self.gravados.append(fonte)
                self.log("%s: %d ROI(s) em arquivo próprio, %.1f s"
                         % (reg["rotulo_curto"], len(gravadas), time.time() - inicio))
            except (MemoryError, OSError, RuntimeError, ValueError, SemContornoSelecionado) as erro:
                self.log("Aviso: comparação %s não gravada: %s" % (reg["rotulo_curto"], motivo_do_erro(erro)))
            finally:
                shutil.rmtree(pasta, ignore_errors=True)
        return feitos

    def _completar_com_study(self, rt, complementos, study, compartilhadas):
        """Acrescenta os pontos validados no STUDY ao mesmo frame e cria números únicos."""
        import pydicom
        completo = pydicom.dcmread(str(rt))
        origem = pydicom.dcmread(str(study))
        for tag in ("StudyInstanceUID", "FrameOfReferenceUID"):
            if getattr(origem, tag) != getattr(completo, tag):
                raise ValueError("Os dois conjuntos não pertencem à mesma geometria.")
        nomes = set(compartilhadas.values())
        numeros = {}
        maior = max((int(r.ROINumber) for r in completo.StructureSetROISequence), default=0)
        nomes_complementares = {str(r.ROIName) for r in completo.StructureSetROISequence}
        for roi in origem.StructureSetROISequence:
            nome = str(roi.ROIName)
            if nome not in nomes:
                continue
            if nome in nomes_complementares:
                raise ValueError("Colisão entre ROI do STUDY e complemento do FULL: " + nome)
            maior += 1
            numeros[int(roi.ROINumber)] = maior
            roi.ROINumber = maior
            completo.StructureSetROISequence.append(roi)
        if len(numeros) != len(nomes):
            raise ValueError("O STUDY mudou durante a montagem do FULL.")
        for tag in ("ROIContourSequence", "RTROIObservationsSequence"):
            for item in getattr(origem, tag):
                novo = numeros.get(int(item.ReferencedROINumber))
                if novo is not None:
                    item.ReferencedROINumber = novo
                    if tag == "RTROIObservationsSequence":
                        item.ObservationNumber = novo
                    getattr(completo, tag).append(item)
        completo.save_as(str(rt))
        return dict(complementos, **compartilhadas)

    def _unioes_do_neuro(self, neuro):
        """(uniões com as peças do NEURO RT já na grade da série, [(união, peças que não saíram)])."""
        from radai_neuro_rodar import ler_mascaras
        lidas = {}
        try:
            for k, m in ler_mascaras(neuro.get("mascaras")).items():
                lidas[k] = self.engine.MascaraCompacta.de(m)
        except (OSError, ValueError, KeyError) as erro:
            self.log("Aviso: as estruturas do NEURO RT não chegaram às uniões (%s)." % motivo_do_erro(erro)[:120])
        lida = self.serie_lida()
        if lidas and lida is not None and next(iter(lidas.values())).shape != lida[1].shape:
            self.log("Aviso: as estruturas do NEURO RT vieram fora da grade desta série e não entram nas uniões.")
            lidas = {}
        unioes, faltas = [], []
        for u in neuro["unioes"]:
            pecas = [k for k in u.get("de") or () if str(k).startswith("neuro:")]
            faltam = [self.engine.nome_clinico(k) for k in pecas if k not in lidas]
            if faltam:
                faltas.append((str(u["nome"]), faltam))
                self.log("Revisão anatômica: %s: falta %s." % (u["nome"], ", ".join(faltam)))
            unioes.append(dict(u, prontas={k: lidas[k] for k in pecas if k in lidas}))
        return unioes, faltas

    def _gravar_unioes_do_neuro(self, unioes, nomes_no_arquivo):
        """RTSTRUCT só com as uniões, margens, subtrações e vazias de uma série em que a base não rodou."""
        engine = self.engine
        import pydicom
        masks, construcoes, densidade = {}, {}, {}
        com_conta = [u for u in unioes if not u.get("vazia")]
        novas, _num, textos, _unioes, _n = engine._nomes_do_entregue(
            [], [], masks, {}, None, com_conta, construcoes, densidade, self._log, grade=self.grade())
        novas = [e for e in novas if e[1] not in nomes_no_arquivo]
        rt, gravadas = None, {}
        if novas:
            rt, _feitas = engine.build_rtstruct(
                self.stage, {e[0]: masks[e[0]] for e in novas}, tasks=self.tasks, versao_worker=self.versao + " RadAI_STUDY",
                cru=True, descontar=False, contornos_subpixel=True, nomes_por_roi={e[0]: e[1] for e in novas},
                cores_por_roi={e[0]: e[2] for e in novas}, modalidade="MR", origem={e[0]: e[3] for e in novas},
                perfil_contornos="padrao", construcoes=construcoes, cabecalhos_rt=self._cabecalhos_rt, log=self._log)
            ds = pydicom.dcmread(str(rt))
            for roi in ds.StructureSetROISequence:
                roi.ROIDescription = str(textos.get(str(roi.ROIName)) or "")[:1024]
            ds.save_as(str(rt))
            gravadas = {e[0]: e[1] for e in novas}
        vazias = engine._vazias_do_entregue([u for u in unioes if u.get("vazia")],
                                            [*nomes_no_arquivo, *gravadas.values()], self._log)
        return rt, gravadas, vazias

    def _acrescentar_vazias(self, rt, vazias):
        import pydicom
        from pydicom.dataset import Dataset
        ds = pydicom.dcmread(str(rt))
        numero = max((int(r.ROINumber) for r in ds.StructureSetROISequence), default=0)
        for nome, cor, texto in vazias:
            numero += 1
            roi, rc, obs = Dataset(), Dataset(), Dataset()
            roi.ROINumber, roi.ROIName, roi.ROIDescription = numero, nome, texto
            roi.ReferencedFrameOfReferenceUID = ds.StructureSetROISequence[0].ReferencedFrameOfReferenceUID
            roi.ROIGenerationAlgorithm = "MANUAL"
            rc.ReferencedROINumber, rc.ROIDisplayColor = numero, list(cor)
            obs.ObservationNumber = obs.ReferencedROINumber = numero
            obs.RTROIInterpretedType, obs.ROIInterpreter = "", ""
            ds.StructureSetROISequence.append(roi)
            ds.ROIContourSequence.append(rc)
            ds.RTROIObservationsSequence.append(obs)
        ds.save_as(str(rt))
        return {self.engine.PREFIXO_DA_VAZIA + nome: nome for nome, _cor, _texto in vazias}

    def _somar_neuro(self, rt, gravadas, neuro):
        """Leva ao arquivo as estruturas do NEURO RT. O nome que já está nele fica como está."""
        import pydicom
        for origem in neuro["rts"]:
            tem = {str(r.ROIName) for r in pydicom.dcmread(str(origem), specific_tags=["StructureSetROISequence"]).StructureSetROISequence}
            usados = {str(r.ROIName) for r in pydicom.dcmread(str(rt), specific_tags=["StructureSetROISequence"]).StructureSetROISequence}
            novas = {k: nome for k, nome in neuro["nomes"].items() if nome in tem and nome not in usados}
            if novas:
                gravadas = self._completar_com_study(rt, gravadas, origem, novas)
        return gravadas

    def _entregar_neuro(self, neuro, modo, oar_fora=None, full=False):
        """Só o NEURO RT desenhou: o RTSTRUCT dele, sem o que não foi pedido, vira o arquivo da série."""
        import shutil
        import tempfile
        import pydicom
        import radai_sets
        t0 = time.time()
        if not neuro["rts"] or not (neuro["nomes"] or neuro.get("unioes")):
            raise SemContornoSelecionado("Nenhuma estrutura selecionada gerou contorno válido.")
        pasta = tempfile.mkdtemp(prefix=self.engine.PREFIXO_TEMP_DO_OAR)
        rt, pedidos = os.path.join(pasta, "RS.dcm"), set(neuro["nomes"].values())
        unioes, sem_as_pecas = self._unioes_do_neuro(neuro) if neuro.get("unioes") else ([], [])
        das_unioes = None
        try:
            self.informar_tarefa("__pos", "completed")
            self.informar_tarefa("__gravar", "running")
            das_unioes, feitas, vazias = (self._gravar_unioes_do_neuro(unioes, pedidos) if unioes else (None, {}, []))
            # GUARDA: quando só as uniões foram pedidas, o arquivo nasce delas. O RTSTRUCT do NEURO RT sem nenhuma ROI não serve de base.
            ds = pydicom.dcmread(str(neuro["rts"][0] if pedidos else das_unioes or neuro["rts"][0]))
            for nome in [str(r.ROIName) for r in ds.StructureSetROISequence]:
                if nome not in pedidos and nome not in feitas.values():
                    self.engine._tirar_roi_do_dataset(ds, nome)
            tem = {str(r.ROIName) for r in ds.StructureSetROISequence}
            ds.save_as(rt)
            gravadas = self._somar_neuro(rt, {k: n for k, n in neuro["nomes"].items() if n in tem}, neuro)
            if feitas:
                gravadas = (self._completar_com_study(rt, gravadas, das_unioes, feitas)
                            if not tem.intersection(feitas.values()) else {**gravadas, **feitas})
            if vazias:
                gravadas = {**gravadas, **self._acrescentar_vazias(rt, vazias)}
            pedidos |= {str(u["nome"]) for u in unioes}
            destinos = {}
            for cod in ("oar", "full") if full else ("oar",):
                ds = pydicom.dcmread(rt)
                ds.StructureSetLabel = radai_sets.rotulo_dicom(cod)[:16]
                if cod == "full":
                    ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID = pydicom.uid.generate_uid()
                ds.save_as(rt)
                destino = self._alvo(radai_sets.POR_COD[cod]["infixo"])
                gravadas = self._publicar_entrega(rt, destino, gravadas)
                destinos[cod] = destino
                self.gravados.append(cod)
        finally:
            shutil.rmtree(pasta, ignore_errors=True)
            if das_unioes:
                _apagar_temp_do_rs(das_unioes, self.engine)
        self.nomes_da_entrega = {"chaves": dict(gravadas), "origem": dict.fromkeys(gravadas, "NEURO RT")}
        self.rois_do_study, self._nomes_do_study, self.meta_do_full = frozenset(gravadas), dict(gravadas), {}
        nomes = sorted(gravadas.values())
        self.log("STUDY: %d ROI(s) do NEURO RT, %.1f s" % (len(nomes), time.time() - t0))
        return {"entregue": destinos["oar"], "oar": destinos["oar"], "full": destinos.get("full"), "estruturas": nomes,
                "estruturas_full": nomes if full else [], "segundos": time.time() - t0, "modo": modo, "etapas": [], "tempos": [],
                "fora": [], "oar_fora": list(oar_fora or ()), "oar_fora_por_regiao": {}, "oar_fora_por_substituicao": {},
                "study_vazio": None, "parcial": None,
                "rois_sem_contorno": sorted(pedidos - set(nomes) - {n for n, _falta in sem_as_pecas}) + _com_a_falta(sem_as_pecas)}

    def _publicar_entrega(self, rt, destino, propostas):

        import pydicom
        ds = pydicom.dcmread(str(rt), specific_tags=["SOPClassUID", "StructureSetROISequence", "ROIContourSequence"])
        if str(ds.SOPClassUID) != str(pydicom.uid.RTStructureSetStorage):
            raise ValueError("O arquivo gerado não é um RTSTRUCT.")
        validas = {int(rc.ReferencedROINumber) for rc in ds.ROIContourSequence
                   if any(int(getattr(c, "NumberOfContourPoints", 0)) >= 3
                          for c in (getattr(rc, "ContourSequence", None) or ()))}
        declaradas = {str(r.ROIName) for r in ds.StructureSetROISequence}
        self.ausentes_no_rt = sorted(k for k, nome in propostas.items() if nome not in declaradas)
        # GUARDA: a estrutura vazia do protocolo próprio sai de propósito sem contorno.
        pedidas_vazias = {str(nome) for k, nome in propostas.items() if str(k).startswith("vazia:")}
        validas.update(int(r.ROINumber) for r in ds.StructureSetROISequence
                       if str(r.ROIName) in pedidas_vazias)
        nomes = {str(r.ROIName) for r in ds.StructureSetROISequence if int(r.ROINumber) in validas}
        gravadas = {k: nome for k, nome in propostas.items() if nome in nomes}
        if self.modalidade == "MR":
            conferir = {gravadas[k] for k in ("prostate", "urinary_bladder", "spleen") if k in gravadas}
            por_numero = {int(row.ROINumber): str(row.ROIName) for row in ds.StructureSetROISequence}
            for rc in ds.ROIContourSequence:
                nome = por_numero.get(int(rc.ReferencedROINumber))
                if nome in conferir:
                    planos = {str(im.ReferencedSOPInstanceUID) for c in rc.ContourSequence
                              for im in getattr(c, "ContourImageSequence", ())}
                    if 0 < len(planos) <= 3:
                        self.log("Aviso: %s em apenas %d plano(s) adquirido(s) da RM; conferir cobertura." % (nome,len(planos)))

        if not gravadas:
            raise SemContornoSelecionado("Nenhuma estrutura selecionada gerou contorno válido.")
        vazias = [str(r.ROIName) for r in ds.StructureSetROISequence if int(r.ROINumber) not in validas]
        if vazias:
            completo = pydicom.dcmread(str(rt))
            for nome in vazias:
                self.engine._tirar_roi_do_dataset(completo, nome)
            completo.save_as(str(rt))
        origens = getattr(self, "_origem_das_estruturas", None) or {}
        self.a_publicar = {"chaves": {str(k): str(n) for k, n in gravadas.items()},
                           "origem": {str(k): str(origens[k]) for k in gravadas if origens.get(k)}}
        try:
            self._gravar_arquivo(rt, destino)
        finally:
            self.a_publicar = None
        self._conferir_lado(ds, gravadas)
        return gravadas

    def _conferir_lado(self, ds, gravadas):
        da_coclea = [{"tipo": "coclea", "nomes": [gravadas[k]], "textos": t} for k, t in self._da_coclea.items() if k in gravadas]
        self.lados.extend(a for a in da_coclea if a not in self.lados)
        try:
            import radai_lado
            novos = [a for a in radai_lado.conferir(ds, gravadas) if a not in self.lados]
        except Exception as erro:
            self.log("Aviso: o lado das estruturas não foi conferido (%s)." % type(erro).__name__)
            return
        if novos:
            self.lados.extend(novos)
            self.log("Aviso: " + radai_lado.linha(novos))

    def _entregar_snc(self, snc, oar_fora, full, rapido, modo, snc_modelo, fast_nivel=2, nomes=None):
        import radai_sets
        from radai_snc_rm import NOMES_TPS
        NOMES_TPS = nomes or NOMES_TPS
        import numpy as np
        t0 = time.perf_counter()
        cod = "full" if full else "oar"
        reg = radai_sets.POR_COD[cod]
        excluidas = {str(k).casefold() for k in oar_fora}
        pedidas = {k for k, nome in NOMES_TPS.items()
                   if k.casefold() not in excluidas and nome.casefold() not in excluidas}
        masks = {k: m for k, m in snc.items() if k in pedidas and m is not None and np.any(m)}
        if not masks:
            raise RuntimeError("Nenhuma das estruturas selecionadas para SNC em RM gerou volume.")
        meta = {}
        rt = None
        try:
            self.informar_tarefa("__pos", "completed")
            self.informar_tarefa("__gravar", "running")
            rt, gravadas = self.engine.build_rtstruct(self.stage, masks, tasks=self.tasks,
                versao_worker=self.versao + " " + reg["nome"], rotulo=radai_sets.rotulo_dicom(cod),
                cru=True, contornos_subpixel=True, nomes_por_roi=NOMES_TPS,
                modalidade="MR", origem={k: "NEURO RT / " + snc_modelo for k in masks},
                observacoes={k: "NEURO RT / modelo %s / classe %s" % (snc_modelo, k) for k in masks},
                perfil_contornos="fast" if rapido else "padrao", meta=meta,
                cabecalhos_rt=self._cabecalhos_rt, log=self._log,
                **({"fast_nivel": fast_nivel} if fast_nivel != 2 else {}))
            destino = self._alvo(reg["infixo"])
            gravadas = self._publicar_entrega(rt, destino, gravadas)
            self.nomes_da_entrega = {"chaves": dict(gravadas), "origem": dict.fromkeys(gravadas, snc_modelo)}
            self.gravados.append(cod)
        finally:
            if rt:
                _apagar_temp_do_rs(rt, self.engine)
        segundos = time.perf_counter() - t0
        faltam = sorted(pedidas - set(gravadas))
        if faltam:
            self.log("Revisão anatômica: SNC em RM: ROI sem volume: " + ", ".join(NOMES_TPS[k] for k in faltam))
        self.meta_do_full = meta
        return {"entregue": destino, "oar": None if full else destino,
                "full": destino if full else None, "estruturas": sorted(gravadas.values()),
                "estruturas_full": sorted(gravadas.values()) if full else [],
                "segundos": segundos, "modo": modo, "etapas": [], "tempos": [],
                "fora": [], "oar_fora": list(oar_fora), "oar_fora_por_regiao": {},
                "oar_fora_por_substituicao": {}, "study_vazio": None,
                "parcial": ({"conjunto": cod, "motivo": "O gravador não incluiu as ROIs declaradas: " +
                                         ", ".join(self.ausentes_no_rt)} if self.ausentes_no_rt else None),
                "rois_sem_contorno": [NOMES_TPS[k] for k in faltam if k not in self.ausentes_no_rt]}

    def plugins(self, cruas):
        import radai_sets
        feitos = []
        for task in sorted(cruas or {}):
            reg = radai_sets.PLUGIN_DA_TASK.get(task)
            if reg is None:
                continue
            try:
                vista = vista_do_plugin(task, cruas[task])
                if not len(vista):
                    continue
                if reg.get("achado"):
                    self.log(u"ACHADO: a task %s (ato declarado) sai no arquivo "
                             u"próprio %s%s"
                             % (task, radai_sets.rotulo_dicom(reg["cod"]),
                                u" e no FULL" if task in radai_sets.TASKS_TAMBEM_INDIVIDUAIS
                                else u" — fora do FULL"))
                if self.conjunto(reg["cod"], vista, "nosso", derivar=False):
                    feitos.append(reg["cod"])
            except Exception as e:
                self.log(u"nao consegui gravar o plugin %s (%s) — os outros "
                         u"conjuntos nao foram afetados" % (task, str(e)[:120]))
                self._tracinho()
        return feitos

    def ai_completo_antigo(self, cruas, cads_da_serie=None, cervicais=None):
        juntas = UniaoDeCruas([m for m in (cruas or {}).values() if m])
        if not len(juntas):
            return None
        try:
            juntas, origem_full = self.engine.curar(
                juntas, {"cads": cads_da_serie or {}})
        except Exception as e:
            self.log("nao consegui curar o FULL (%s)" % str(e)[:120])
            self._tracinho()
            return None
        if cervicais:
            try:
                juntas = UniaoDeCruas([juntas, cervicais])
                origem_full = dict(origem_full or {})
                for _n in cervicais:
                    origem_full[_n] = "hnlnl"
                self.log("FULL: +%d nivel(is) cervical(is)"
                         % len(cervicais))
            except Exception as e:
                self.log("nao consegui juntar os niveis cervicais ao "
                         "FULL (%s)" % str(e)[:120])
                self._tracinho()
        return self.conjunto("full", juntas, "nosso", origem=origem_full,
                             derivar=True)

    def nv(self, masks):
        return self.conjunto("nv", masks, "nv")

    vista3d = nv

    def moose(self, masks):
        return self.conjunto("mse", masks, "moose")

    def cads(self, masks):
        return self.conjunto("cads", masks, "cads")

    def pelvicos(self, masks_nossas):
        return None

    def niveis_cervicais(self, masks):
        if not masks:
            return None
        # GUARDA: o `HNL_` é a camada publicada (o método dos autores), e não
        # a final do FULL.
        publicado = getattr(masks, "publicado", None)
        if publicado:
            masks = publicado
        try:
            import radai_hnlnl as _hn
            try:
                obs = _hn.observacoes_dos_niveis(masks)
            except Exception as e:
                obs = {}
                self.log("nao consegui montar a descricao dos niveis (%s) — "
                         "eles saem sem ela no DICOM" % str(e)[:120])
            # GUARDA: a uniao contem os niveis por definicao; sem declarar,
            # cada par uniao x nivel saia como SOBREPOSICAO no log.
            uniao = dict((n, {"suavizar_mm": 0.0, "recortar_por": (),
                              "contem": (u"Lvl_", u"LNL"), "descricao": u""})
                         for n in (_hn.NOME_DA_UNIAO, _hn.NOME_DA_UNIAO_NEUTRA)
                         if n in masks)
            return self.conjunto("hnl", masks, "hnlnl", derivar=False,
                                 rotulo=_hn.ROTULO_TPS, suavizar_mm=0.0,
                                 observacoes=obs, construcoes=uniao)
        except Exception as e:
            self.log("nao consegui gravar o conjunto dos niveis cervicais "
                     "(%s) — o contorno entregue nao foi afetado" % str(e)[:140])
            self._tracinho()
            return None


MODO_AUTO = "auto"
MODO_PERSO = "perso"


def _juntar_orgaos_dos_motores(masks, origem, extras, log=None):
    orgaos = dict((extras or {}).get("orgaos") or {})
    if not orgaos:
        return masks, origem
    # GUARDA: sem copiar `masks` -- ele e a sobreposicao preguicosa de `curar`,
    # e `dict(masks)` materializaria todas as mascaras cruas de uma vez
    origem = dict(origem or {})
    de = dict((extras or {}).get("origem") or {})
    ja = []
    from radai_fontes_v9 import _tem_volume
    for k, m in orgaos.items():
        if k in masks and _tem_volume((masks,k)):
            ja.append(k)
            continue
        if not _tem_volume((orgaos,k)):
            continue
        masks[k] = m
        origem[k] = de.get(k, u"motor")
    if log:
        try:
            log(u"Preparo: +%d estrutura(s) dos motores selecionados%s" % (
                len(orgaos) - len(ja),
                (u" (ja vinham de outra fonte: %s)" % u", ".join(sorted(ja)))
                if ja else u""))
        except Exception:
            pass
    return masks, origem


def _levar_nervos_ao_quiasma(masks, origem, extras):
    """Completa o nervo óptico eleito até o quiasma, sem entrar nele, nos tratos nem na hipófise."""
    from radai_fontes_v9 import NERVOS_OPTICOS, QUIASMA
    from radai_quiasma import SO_DAQUI
    extras = extras or {}
    elos, sobras = extras.get("elos_opticos") or {}, extras.get("sobras_opticas") or {}
    if not elos or "optic_chiasm" not in masks or origem.get("optic_chiasm") != extras.get("elos_ate", QUIASMA):
        return
    import numpy as np
    from engine import MascaraCompacta
    from radai_via_optica import lascas
    quiasma = np.array(masks["optic_chiasm"], bool)
    vizinhos = np.zeros_like(quiasma)
    for k in SO_DAQUI:
        if k in masks and origem.get(k) == QUIASMA:
            vizinhos |= np.asarray(masks[k])
    for chave in NERVOS_OPTICOS:
        if chave in masks:
            nervo, fonte = np.array(masks[chave], bool), origem.get(chave)
            if chave in sobras.get(fonte, {}):
                nervo &= ~np.asarray(sobras[fonte][chave])
            if chave in elos.get(fonte, {}):
                nervo |= np.asarray(elos[fonte][chave])
            nervo, soltos = lascas(nervo & ~quiasma & ~vizinhos, quiasma)
            quiasma |= soltos
            masks[chave] = MascaraCompacta.de(lascas(nervo, vizinhos)[0])
    masks["optic_chiasm"] = MascaraCompacta.de(quiasma)


def _soldar_via_optica(masks, espaco, log=None):
    """Nervos, quiasma e tratos numa peça que o contorno ainda mostra, e a conferência de cada nervo. `espaco` em mm, (z, y, x)."""
    import numpy as np
    from engine import MascaraCompacta
    from radai_fontes_v9 import NERVOS_OPTICOS
    from radai_via_optica import HASTE, TRATOS, soldar
    via = {k: MascaraCompacta.de(masks[k]) for k in (*NERVOS_OPTICOS, "optic_chiasm", *TRATOS) if k in masks}
    limites = {k: m.limites_ativos() for k, m in via.items() if m.any()}
    if "optic_chiasm" not in limites or not limites.keys() & set(NERVOS_OPTICOS):
        return
    cx = tuple(slice(max(0, min(a for a, _ in e) - 4), min(n, max(b for _, b in e) + 5))
               for n, e in zip(via["optic_chiasm"].shape, zip(*limites.values())))
    antes = {k: via[k].recorte(cx) for k in limites}
    fora = np.zeros(antes["optic_chiasm"].shape, bool)
    for k in ("pituitary", HASTE, "brain_brainstem"):
        if k in masks:
            fora |= MascaraCompacta.de(masks[k]).recorte(cx)
    depois, soltas = soldar(antes, np.array(espaco, float), fora)
    for k, parte in depois.items():
        if (parte != antes[k]).any():
            masks[k] = MascaraCompacta(via[k].shape, cx, parte)
    if log:
        lados = [u"esquerdo" if k.endswith("_left") else u"direito" for k in NERVOS_OPTICOS if k in soltas]
        log(u"via óptica: ainda há falha entre o nervo %s e o quiasma; confira o trajeto" % u" e o ".join(lados) if lados else
            u"via óptica: ainda há falha entre o quiasma e os tratos; confira o trajeto" if soltas else
            u"via óptica: nervos, quiasma e tratos numa peça só")


def _coclea_em_dois_cortes(masks, grade, hu, log=None):
    """A cóclea tem perto de 5 mm de altura: com corte de até 3 mm, a que veio num corte só ganha o vizinho.

    Entra do lado em que o osso temporal repete o desenho, com metade da área, que é o que falta em média do volume.
    """
    if grade.spacing[0] > 3.05:
        return
    import numpy as np
    from scipy import ndimage as ndi
    from engine import MascaraCompacta
    for k, lado in (("cochlea_left", u"esquerda"), ("cochlea_right", u"direita")):
        m = MascaraCompacta.de(masks[k]) if k in masks else None
        if m is None or not m.any() or m.caixa[0].stop - m.caixa[0].start != 1:
            continue
        z, cx = m.caixa[0].start, tuple(slice(max(0, c.start - 8), min(n, c.stop + 8)) for c, n in zip(m.caixa[1:], m.shape[1:]))
        pe = m.recorte((slice(z, z + 1), *cx))[0]
        volta = ndi.distance_transform_edt(~pe, grade.spacing[1:]) <= 3
        iguais = {v: np.nan_to_num(np.corrcoef(hu[z][cx][volta], hu[v][cx][volta])[0, 1], nan=-1) for v in (z - 1, z + 1) if 0 <= v < m.shape[0]}
        novo, onde = max(iguais, key=iguais.get), np.argwhere(pe)
        perto = np.argsort(np.linalg.norm((onde - onde.mean(0)) * grade.spacing[1:], axis=1), kind="stable")[:max(4, round(len(onde) / 2))]
        dois = np.zeros((2, *pe.shape), bool)
        dois[int(novo < z)] = pe
        dois[(int(novo > z), *onde[perto].T)] = True
        masks[k] = MascaraCompacta(m.shape, (slice(min(z, novo), max(z, novo) + 1), *cx), dois)
        if log:
            log(u"cóclea %s: veio num corte só; o vizinho entrou pelo desenho do osso temporal" % lado)


COCLEA_ML = (0.03, 0.5)
OSSO_PETROSO_HU, AR_DO_OUVIDO_HU = 300, -200
FECHO_DO_PETROSO_MM = 3.0


def _coclea_no_osso(masks, grade, hu, log=None):
    """A cóclea fica dentro do osso petroso, numa peça só. Devolve {chave: avisos} da que não cabe nele ou tem volume fora do esperado."""
    import numpy as np
    from scipy import ndimage as ndi
    from engine import MascaraCompacta
    esp, avisos = np.asarray(grade.spacing, float), {}
    folga = np.ceil((2 * FECHO_DO_PETROSO_MM + 1) / esp).astype(int) + 1
    for k, lado in (("cochlea_left", u"esquerda"), ("cochlea_right", u"direita")):
        m = MascaraCompacta.de(masks[k]) if k in masks else None
        if m is None or not m.any():
            continue
        cx = tuple(slice(max(0, c.start - f), min(n, c.stop + f)) for c, f, n in zip(m.caixa, folga, m.shape))
        pe, h = np.asarray(m.recorte(cx), bool), np.asarray(hu[cx])
        osso = h > OSSO_PETROSO_HU
        # GUARDA: a cóclea é um canal com líquido dentro do osso denso. O fechamento a inclui; a caixa do tímpano, com ar, não.
        perto = ndi.distance_transform_edt(~osso, sampling=esp) <= FECHO_DO_PETROSO_MM if osso.any() else osso
        cheio = perto if perto.all() else ndi.distance_transform_edt(perto, sampling=esp) > FECHO_DO_PETROSO_MM
        fica = pe & (osso | cheio & (h > AR_DO_OUVIDO_HU))
        lab, n = ndi.label(fica, np.ones((3, 3, 3)))
        if n > 1:
            fica = lab == np.bincount(lab[lab > 0]).argmax()
        textos, sai = [], int(pe.sum() - fica.sum())
        if fica.sum() < .5 * pe.sum():
            textos.append(u"A cóclea da rede cai fora do osso petroso nesta TC: refazer à mão.")
        elif sai:
            masks[k], pe = MascaraCompacta(m.shape, cx, fica), fica
            if log:
                log(u"cóclea %s: %d voxels fora do osso petroso saíram" % (lado, sai))
        ml = float(pe.sum() * np.prod(esp)) / 1000
        if not COCLEA_ML[0] <= ml <= COCLEA_ML[1]:
            textos.append(u"Cóclea com %s mL, fora do esperado (0,03 a 0,5 mL): conferir a forma." % ("%.2f" % ml).replace(".", ","))
        if textos:
            avisos[k] = textos
            if log:
                log(u"cóclea %s: %s" % (lado, " ".join(textos)))
    return avisos


def _juntar_alvos_dos_motores(masks, origem, construcoes, observacoes,
                              extras, permitidos, log=None):
    alvos = dict((extras or {}).get("alvos") or {})
    obs = dict((extras or {}).get("observacoes") or {})
    for k, texto in obs.items():
        if k in (extras or {}).get("orgaos", {}) and texto and origem.get(k) == (extras or {}).get("origem", {}).get(k):
            observacoes[k] = texto
    if not alvos:
        return
    alvos = {k: m for k, m in alvos.items() if k in permitidos}
    from radai_axila import pode_sobrepor
    de = dict((extras or {}).get("origem") or {})
    for k, m in alvos.items():
        masks[k] = m
        origem[k] = de.get(k, u"motor")
        construcoes[k] = {
            "suavizar_mm": 0.0, "recortar_por": (), "contem": pode_sobrepor(k),
            "descricao": u""}
        if obs.get(k):
            observacoes[k] = obs[k]
    if log:
        try:
            log(u"Preparo: +%d alvo(s) destinados à entrega"
                % len(alvos))
        except Exception:
            pass


def normalizar_modo(valor):
    try:
        import radai_modes
        return radai_modes.normalizar_modo(valor)
    except Exception:
        v = str(valor or "").strip().lower()
        return v if v in (MODO_AUTO, MODO_PERSO) else MODO_AUTO


PROTOCOLOS_DE_PESCOCO = frozenset(("cabeca_pescoco", "cabeca_pescoco_simples"))


def exclusoes_do_contexto_study(modo, modalidade, protocolos, regioes, full=False):
    import radai_sets
    sbrt = modo == MODO_PERSO and bool(set(protocolos or ()) & {"sbrt", "sbrt_figado", "sbrt_pulmao", "sbrt_torax"})
    fora = set() if full or sbrt else set(radai_sets.SO_NOS_SBRT)
    anatomia = set(regioes or ())
    if modo == MODO_AUTO and modalidade == "CT" and "cabeca_pescoco" in anatomia:
        cranianas = set()
        for task in ("head_glands_cavities", "headneck_bones_vessels", "headneck_muscles",
                     "head_muscles", "craniofacial_structures"):
            cranianas.update(rotulos_da_task_marcada(task))
        fora.update((cranianas | {"inner_ear_left", "inner_ear_right"}) -
                    DESTINOS_DOS_PROTOCOLOS["cabeca_pescoco_simples"])
    if modo != MODO_PERSO and modalidade == "CT" and "torax" in anatomia and not anatomia.intersection(("abdome", "pelve")):
        fora.update(("bag_bowel_oar", "anus"))
    pescoco = ("cabeca_pescoco" in anatomia if modo != MODO_PERSO else
               bool(set(protocolos or ()) & PROTOCOLOS_DE_PESCOCO))
    if modalidade == "CT" and not full and not pescoco:
        # GUARDA: sem pescoco detectado no AUTO nem protocolo de pescoco, o esofago sai inteiro num so Esophagus_ai.
        fora.add("esophagus_cervical")
    return fora


def fora_sem_protocolo(protocolos=(), protocolos_3d=(), marcadas=(), pedidas=(), *,
                       modo=MODO_AUTO, modalidade="CT", full=False):
    """O que não sai porque ninguém pediu: próstata, vesículas, loja e útero ficam fora do AUTO e do FULL.

    marcadas são as tarefas ligadas à mão. pedidas são as chaves que outro pedido já nomeia, como o protocolo próprio.
    A máscara continua disponível para quem depende dela, como a Bag_Bowel_OAR.
    """
    import radai_sets
    if modalidade == "MR" and modo == MODO_PERSO and not full:
        # GUARDA: a RM não tem protocolo de pelve; sem esta saída a próstata dela não teria caminho nenhum.
        return frozenset()
    saem = set(pedidas)
    for cod in (*(protocolos or ()), *(protocolos_3d or ())):
        saem.update(DESTINOS_DOS_PROTOCOLOS.get(cod, ()))
    if "cads_556_prostate" in (marcadas or ()):
        saem.update(("prostate", "seminal_vesicles"))
    return radai_sets.SO_POR_PROTOCOLO - saem


def permitidos_do_oar(oar_fora=None, log=None, engine=None, adicionais=()):
    import radai_sets
    base = frozenset(set(radai_sets.PERMITIDOS_NO_OAR) | set(adicionais))
    pedidos = []
    if isinstance(oar_fora, (list, tuple, set, frozenset)):
        pedidos = [str(x or "").strip() for x in oar_fora]
    elif oar_fora:
        pedidos = [s.strip() for s in str(oar_fora).replace(";", ",")
                   .split(",")]
    pedidos = [p for p in pedidos if p]
    if not pedidos:
        return base, []
    por_nome = {}
    for k in base:
        por_nome[str(k).lower()] = k
    try:
        if engine is None:
            import engine as _e
            engine = _e
        for k in base:
            nf = str(engine.nome_clinico(k))
            por_nome.setdefault(nf.lower(), k)
    except Exception:
        pass
    for nova, velha in (getattr(radai_sets, "MESMA_ROI_NO_OAR", None)
                        or {}).items():
        if nova in base:
            por_nome.setdefault(str(velha).lower(), nova)
    tiradas, ignoradas = [], []
    for p in pedidos:
        k = por_nome.get(p.lower())
        if k is None:
            ignoradas.append(p)
        else:
            for par in radai_sets.chaves_da_mesma_roi(k):
                if par in base and par not in tiradas:
                    tiradas.append(par)
    if log:
        try:
            if tiradas:
                log(u"Estruturas excluídas desta entrega: %s" % u", ".join(tiradas))
            if ignoradas:
                log(u"oar_fora: ignorei %s — nao esta(o) na lista do OAR"
                    % u", ".join(ignoradas))
        except Exception:
            pass
    return frozenset(base - set(tiradas)), tiradas


def permitidos_do_protocolo(protocolo, oar_fora=None, log=None):
    import radai_sets
    p = dict(protocolo or {})
    sel = radai_sets.selecao_do_protocolo(p)
    if isinstance(oar_fora, (list, tuple, set, frozenset)):
        pedidos = [str(x or "").strip() for x in oar_fora]
    else:
        pedidos = [s.strip() for s in str(oar_fora or "").replace(";", ",").split(",")]
    try:
        import engine as _e
        _clinico = _e.nome_clinico
    except Exception:
        _clinico = lambda k: k
    chaves_por_nome = {}
    for k in sel["chaves"]:
        for nome in (k, _clinico(k)):
            chaves_por_nome.setdefault(str(nome).casefold(), []).append(k)
    tiradas = list(dict.fromkeys(k for p in pedidos for k in chaves_por_nome.get(p.casefold(), ())))
    # GUARDA: o NEURO RT entrega no próprio RTSTRUCT. Pedido como contorno desta base, ele sairia como estrutura que faltou.
    chaves = [k for k in sel["chaves"] if k not in tiradas and not k.startswith("neuro:")]
    nome = u"%s" % (p.get("nome") or p.get("id") or u"?")
    if log:
        try:
            log(u"STUDY pelo protocolo proprio «%s»: %d estrutura(s) e %d "
                u"uniao(oes)" % (nome, len(chaves), len(sel["unioes"])))
            for item, motivo in sel["recusadas"]:
                log(u"STUDY: protocolo proprio «%s»: %s nao entra (%s)"
                    % (nome, item, motivo))
            if tiradas:
                log(u"Estruturas excluídas desta entrega: %s" % u", ".join(tiradas))
        except Exception:
            pass
    return frozenset(chaves), tiradas, list(sel["unioes"])


def _dizer_fora_por_regiao(fora_regiao, nomes, log, arquivo, destino,
                           engine=None):
    if not fora_regiao or not log:
        return
    try:
        _n = dict(nomes or {})
    except Exception:
        _n = {}
    for k in sorted(fora_regiao):
        nome = _n.get(k)
        if nome is None:
            try:
                nome = engine.nome_clinico(k)
            except Exception:
                nome = k
        try:
            log(u"%s desta serie SEM %s (%s): %s — %s"
                % (arquivo, nome, k, fora_regiao[k], destino))
        except Exception:
            pass


def _ilhas_do_arquivo(ilhas, nomes, log=None):
    ilhas = list(ilhas or [])
    try:
        chaves = set(str(k) for k in dict(nomes or {}))
    except Exception:
        return ilhas
    if not chaves:
        return ilhas
    fica = [x for x in ilhas if str(x.get("nome")) in chaves]
    tirou = [str(x.get("nome")) for x in ilhas
             if str(x.get("nome")) not in chaves]
    if tirou and log:
        try:
            log(u"ilhas em revisao: %d fora da lista — nao estao neste "
                u"arquivo (%s)" % (len(tirou), u", ".join(sorted(tirou))))
        except Exception:
            pass
    return fica


def _apagar_temp_do_oar(rt_oar, engine=None):
    try:
        import shutil
        prefixo = getattr(engine, "PREFIXO_TEMP_DO_OAR", None)
        pasta = os.path.dirname(str(rt_oar or ""))
        if (prefixo and pasta and os.path.basename(pasta).startswith(prefixo)
                and os.path.isdir(pasta)):
            shutil.rmtree(pasta, ignore_errors=True)
    except Exception:
        pass


def _apagar_temp_do_rs(rt, engine=None):
    try:
        import shutil
        prefixo = getattr(engine, "PREFIXO_TEMP_DO_RS", None)
        pasta = os.path.dirname(str(rt or ""))
        if (prefixo and pasta and os.path.basename(pasta).startswith(prefixo)
                and os.path.isdir(pasta)):
            shutil.rmtree(pasta, ignore_errors=True)
    except Exception:
        pass


def _pecas_da_base(unioes):
    """O que as uniões do protocolo pedem à base desta suíte. As peças do NEURO RT chegam prontas em `prontas`."""
    return {k for u in unioes for k in u.get("de", ()) if not str(k).startswith("neuro:")}


def _com_a_falta(faltas):
    """A união ou margem com o nome da peça que não saiu ao lado, que é como ela aparece no cartão da fila."""
    return ["%s (falta %s)" % (nome, ", ".join(falta)) for nome, falta in faltas]


def motivo_do_erro(e):
    nome = type(e).__name__
    texto = str(e).strip()
    return u"%s: %s" % (nome, texto) if texto else nome


def rotular_rtstruct(caminho, rotulo, nome, numero_da_serie, engine=None):
    import pydicom
    ds = pydicom.dcmread(str(caminho))
    ds.StructureSetLabel = str(rotulo)[:16]
    ds.StructureSetName = str(nome)[:64]
    ds.SeriesDescription = (str(nome) + " - comparacao, nao e o entregue")[:64]
    ds.SeriesNumber = int(numero_da_serie)
    descricao = str(getattr(ds, "StructureSetDescription", "") or "")
    ds.StructureSetDescription = (
        "%s: modelo de comparacao, gravado em arquivo proprio. %s" % (nome, descricao))[:1024]
    ds.save_as(str(caminho))
    return str(caminho)


def _aceita(fn, nome):
    try:
        import inspect
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return True
    return nome in params



def ossos_da_medula(modalidade, cruas):
    """De onde saem C1, C2 e o crânio que guiam o alto da medula: da base na TC, da tarefa das vértebras na RM."""
    if str(modalidade).upper() == "MR":
        return (cruas or {}).get("vertebrae_mr") or {}
    return cruas_da_base(cruas) or {}


def cruas_da_base(cruas):
    if not cruas:
        return None
    try:
        import radai_tasks as _rt
        familia = _rt.familia_da_task
    except Exception:
        familia = lambda t: t
    for task in cruas:
        if familia(task) == "total":
            return cruas[task]
    return None


def _unir_prostata_do_protocolo(engine, cruas, masks, origem, log, vocab=None):
    """Compõe a glândula na grade da TC antes do acabamento comum do STUDY."""
    def glandula(mapa):
        if mapa is None or "prostate" not in mapa:
            return None
        mask = mapa.compacta("prostate") if hasattr(mapa, "compacta") else mapa["prostate"]
        return engine.MascaraCompacta.de(mask) if mask is not None and mask.any() else None


    ts = glandula(vocab if vocab is not None else cruas_da_base(cruas))
    adicional = glandula(cruas.get("cads_556_prostate"))
    if ts is None and adicional is None:
        return None
    if adicional is None:
        texto = "Fonte: TotalSegmentator. CADS 556 sem contorno prostático disponível para a união."
        log("ProstaticArea_ai: " + texto)
        masks["prostate"] = ts
        origem["prostate"] = engine.FONTE_PADRAO
        return texto
    if ts is None:
        masks["prostate"] = adicional
        origem["prostate"] = "cads_556_prostate"
        texto = "TotalSegmentator sem contorno prostático disponível para a união."
        log("ProstaticArea_ai: " + texto)
        return texto
    if ts.shape != adicional.shape:
        raise ValueError("ProstaticArea_ai: as máscaras de próstata não estão na mesma grade da TC.")
    masks["prostate"] = engine._uniao_compacta((ts, adicional), ts.shape)
    origem["prostate"] = "TotalSegmentator + CADS 556"
    return "União das máscaras de próstata do TotalSegmentator e da CADS 556 antes da suavização."


class _VasosDoPescoco(object):

    def __init__(self, fontes):
        self._f = dict(fontes)

    def __contains__(self, k):
        return k in self._f

    def __getitem__(self, k):
        return self._f[k][k]

    def __len__(self):
        return len(self._f)

    def get(self, k, padrao=None):
        return self[k] if k in self else padrao


def _vasos_do_pescoco(hn, cruas, base, nomes=None, tratadas=None):
    fora = {}
    fontes = [base] if tratadas is None else [tratadas, base]
    try:
        fontes += [m for _k, m in sorted((cruas or {}).items(),
                                        key=lambda kv: str(kv[0]))
                   if m is not base]
    except Exception:
        pass
    for nome in nomes or getattr(hn, "VASOS_DO_PESCOCO", ()):
        if nome == "mandible" and nome in (cruas.get("cads_558") or {}):
            fora[nome] = cruas["cads_558"]
            continue
        for m in fontes:
            try:
                if m is not None and nome in m:
                    fora[nome] = m
                    break
            except Exception:
                continue
    return _VasosDoPescoco(fora)


def _pedir_o_que_os_niveis_leem(engine, masks, extra_pre):
    """Acrescenta ao preparo o vaso e a glândula que os níveis leem; devolve o que entrou só por causa deles."""
    import radai_hnlnl
    opcoes = {"reto_pelvico_jhu": True} if extra_pre.get("reto_pelvico_jhu") else {}
    sem = engine.plano_de_rotulos(extra_pre["para"], set(masks), **opcoes)
    extra_pre["para"] = extra_pre["para"] | set(radai_hnlnl.LIDOS_PELOS_NIVEIS)
    return frozenset(engine.plano_de_rotulos(extra_pre["para"], set(masks), **opcoes) - sem)


def _niveis_com_os_vizinhos(cervicais, masks, cruas, grade, log):
    # GUARDA: vem depois do preparo, que completa o vaso. Antes dele o nível copiaria a falha da rede.
    if grade is None:
        return cervicais
    import radai_hnlnl as hn
    try:
        vizinhos = _vasos_do_pescoco(hn, cruas, cruas_da_base(cruas), tratadas=masks,
                                     nomes=hn.LIDOS_PELOS_NIVEIS + hn.PAREDES_DOS_NIVEIS)
        return hn.com_os_vizinhos(cervicais, vizinhos, grade, log=log)
    except MemoryError:
        raise
    except Exception as e:
        log(u"niveis cervicais: sem o vaso e as glandulas ja tratados (%s); saem como a rede deixou" % str(e)[:120])
        return cervicais


def _parotidas_do_ts():
    import radai_hnlnl as hn
    return hn, dict(hn.PAROTIDAS_DO_TS)


def _parotida_do_ts_so_no_full(masks, sufixo_por_roi, observacoes,
                               fora_substituidas, permitidos, do_study=(), origem=None):
    hn, do_ts = _parotidas_do_ts()
    tirar = set()
    for lado in ("left", "right"):
        ts = do_ts[lado]
        if ts not in masks or (origem or {}).get(ts) == "cubero_hn":
            continue
        tirar.add(ts)
        sufixo_por_roi[ts] = u"_ts"
        observacoes[ts] = u"Parótida do TotalSegmentator para comparação."
        fora_substituidas[ts] = u"A fonte da parótida clínica é o Cubero."
    return frozenset(set(permitidos) - tirar)


def _parotidas_do_viii_no_full(hn, cervicais, masks, grade, log):
    if hn is None:
        return {}
    viii = dict(getattr(cervicais, "viii", None) or {})
    sem_lado = set(getattr(cervicais, "sem_lado", None) or ())
    if not viii:
        for lado, i in hn.INDICE_DO_VIII.items():
            if i in sem_lado:
                log(u"FULL: a parotida %s continua a do TotalSegmentator (o "
                    u"lado do nivel VIII nao se confirmou)"
                    % (u"esquerda" if lado == "left" else u"direita"))
        return {}
    ecm = dict((lado, masks.get(k)) for lado, k in hn.ECM_DO_FULL.items()
               if masks.get(k) is not None)
    ts = dict((lado, masks.get(k)) for lado, k in hn.PAROTIDAS_DO_TS.items()
              if masks.get(k) is not None)
    feitas, motivos = hn.parotidas_do_viii(viii, ecm, grade, log=log, ts=ts)
    for lado, i in hn.INDICE_DO_VIII.items():
        if i in sem_lado:
            motivos[lado] = u"o lado do nivel VIII nao se confirmou"
    fora = {}
    for lado in ("left", "right"):
        chave = hn.PAROTIDAS_DO_VIII[lado]
        if chave in feitas:
            fora[lado] = (chave, feitas[chave], hn.PAROTIDAS_DO_TS[lado])
        else:
            log(u"FULL: a parotida %s continua a do TotalSegmentator (%s)"
                % (u"esquerda" if lado == "left" else u"direita",
                   motivos.get(lado, u"?")))
    return fora


def niveis_cervicais_da_serie(ref, cruas, device="cpu", log=None):
    import time

    def _log(m):
        if log:
            try:
                log(m)
            except Exception:
                pass

    import radai_hnlnl as HN
    ok, motivo = HN.disponivel()
    if not ok:
        _log(u"niveis cervicais: %s" % motivo)
        raise RuntimeError("Níveis cervicais indisponíveis: %s" % motivo)
    base = cruas_da_base(cruas)
    if base is None:
        _log(u"niveis cervicais: nenhuma task da familia `total` (a base de "
             u"CT) deixou rotulos crus nesta execucao — sem eles nao ha "
             u"marco de recorte")
        return {}

    import radai_geom
    import SimpleITK as sitk
    forma = tuple(int(v) for v in reversed(ref.GetSize()))
    grade = radai_geom.Grade.de_sitk(ref)
    vol = sitk.GetArrayViewFromImage(ref)
    import radai_hnlnl_engine as HM
    disp = HM._torch_device(device)
    t0 = time.time()
    prova = None
    vasos = _vasos_do_pescoco(HN, cruas, base)
    try:
        masks = HN.rodar_na_serie(vol, base, forma, grade, device=disp,
                                  log=log, vasos=vasos)
    except Exception as e:
        prova = HM.erro_de_placa(e) if disp != "cpu" else None
        if not prova:
            raise
    if prova:
        _log(u"niveis cervicais: a placa falhou (%s) — refazendo em CPU; o "
             u"recorte e a reamostragem sao refeitos junto, e custam segundos"
             % prova)
        disp = "cpu"
        t0 = time.time()
        masks = HN.rodar_na_serie(vol, base, forma, grade, device=disp,
                                  log=log, vasos=vasos)
    if masks:
        _log(u"niveis cervicais: %d contorno(s) em %ds (%s, %s)"
             % (len(masks), int(time.time() - t0),
                u"CPU" if disp == "cpu" else u"placa", HN.rede_dos_niveis()))
    return masks


def relatorio(gravados):
    import radai_sets
    nomes = [radai_sets.rotulo_dicom(k) if k in ("oar", "full") or k in radai_sets.FONTES_DE_COMPARACAO
             else k for k in (gravados or ())]
    return "RTSTRUCT entregue: " + (", ".join(nomes) if nomes else "nenhum")


PARTE_DE = "parte_de"
PAI_DOS_PASSOS = u"Montagem e gravação do RTSTRUCT"
PAI_DO_FAST = u"OAR_Fast"
PAIS_DOS_PASSOS = (PAI_DOS_PASSOS, PAI_DO_FAST, u"FULL e OAR")
PASSO_DO_OAR = u"Gravação do STUDY"


def e_passo(etapa):
    return isinstance(etapa, dict) and bool(etapa.get(PARTE_DE))


def sem_os_passos(etapas):
    return [e for e in (etapas or ()) if isinstance(e, dict)
            and not e_passo(e)]


def etapas_do_caso(etapas, passos, segundos=None):
    lista = [dict(e) for e in (etapas or ()) if isinstance(e, dict)]
    ja = set((e.get("etapa"), e.get(PARTE_DE)) for e in lista if e_passo(e))
    novos = [dict(p) for p in (passos or ()) if e_passo(p)
             and (p.get("etapa"), p.get(PARTE_DE)) not in ja]
    if not novos:
        return lista
    raiz = PAI_DOS_PASSOS
    for p in novos:
        if p.get(PARTE_DE) in PAIS_DOS_PASSOS:
            raiz = p.get(PARTE_DE)
            break
    for i, e in enumerate(lista):
        if e.get("etapa") == raiz and not e_passo(e):
            return lista[:i + 1] + novos + lista[i + 1:]
    pai = {"etapa": raiz}
    if segundos is not None:
        pai["segundos"] = round(float(segundos), 1)
    return lista + [pai] + novos
