# -*- coding: utf-8 -*-
"""A estrutura corrigida à mão no Click AI Studio, no lugar da que o código desenhou.

`no_dataset` troca as estruturas num RTSTRUCT já lido e refaz as que dependem delas quando a conta é barata; `Corretor`
faz isso no arquivo que uma execução vai gravar e guarda a cópia do código; `do_codigo` acha o desenho do código de volta.
O resumo tem três listas de nomes: `entraram`, `refeitas` e `do_codigo`, a derivada que ficou como o código a fez.
Tudo aqui é rascunho sujeito a revisão médica.
"""
import os
import shutil
import tempfile

import numpy as np

LISTAS = ("entraram", "refeitas", "do_codigo")
SOBRA_ML = 0.5

VIZINHOS_DA_DRENAGEM = {
    "drenagens_mama": ("clavicula", "subclavian_", "brachiocephalic_", "common_carotid", "carotids", "internal_jugular",
                       "great_arteries", "great_veins", "superior_vena_cava", "aorta", "pectoralis", "latissimus", "subscapularis",
                       "serratus", "scapula", "humerus", "rib_", "ribs_", "sternum", "costal_cartilages", "lung", "heart", "trachea",
                       "esophagus", "thyroid_gland", "anterior_scalene", "middle_scalene", "posterior_scalene", "sternocleidomastoid"),
    "pelve_c19": ("iliac_", "great_arteries", "great_veins", "aorta", "inferior_vena_cava", "urinary_bladder", "rectum", "sigmoid",
                  "colon", "small_bowel", "sacrum", "hip_", "bone_pelvic", "femur_", "iliopsoas_", "piriformis", "obturator",
                  "levator_ani", "prostate", "seminal_vesicles", "uterus", "vertebrae_L5", "vertebrae_S1", "gluteus_", "anus"),
    "hnlnl": ("sternocleidomastoid", "anterior_scalene", "middle_scalene", "posterior_scalene", "carotid", "common_carotid",
              "internal_carotid", "carotids", "internal_jugular", "great_arteries", "great_veins", "mandible", "hyoid", "thyroid_",
              "cricoid", "submandibular", "parotid", "trachea", "clavicula", "trapezius", "platysma", "vertebrae_C"),
}


def vazio():
    return {k: [] for k in LISTAS}


def _somar(destino, outro):
    for k in LISTAS:
        destino[k] += [n for n in (outro or {}).get(k) or () if n not in destino[k]]
    return destino


def quantas(pasta, uid):
    """Quantas estruturas da série a pessoa já corrigiu, só pelo cabeçalho do estudo."""
    import radai_estudo_formato as F
    try:
        return int((F.resumo(pasta, uid) or {}).get("editadas") or 0)
    except Exception:
        return 0


def pedidas(serie):
    """A entrega desta série leva as corrigidas? Não, no preparo, no Estudo Anatômico e quando a pessoa pede as do código."""
    s = serie or {}
    return bool(s.get("uid") and s.get("pasta") and not s.get("zip")
                and not any(s.get(k) for k in ("sem_corrigidas", "preparar", "estudo_anatomico")))


def unioes_do_protocolo(protocolo):
    """{nome: {"de", "derivada"}} das uniões e margens que a pessoa montou no protocolo dela."""
    if not protocolo:
        return {}
    import radai_sets
    return {str(u["nome"]).strip(): u for u in radai_sets.selecao_do_protocolo(protocolo)["unioes"] if not u.get("vazia")}


def _casa(chave, nomes):
    """A chave está na lista, inteira ou pelo prefixo. As câmaras do coração não são o coração."""
    return any(chave == n or (n != "heart" and chave.startswith(n)) for alternativas in nomes or () for n in str(alternativas).split("|"))


class _Caso:
    """Um RTSTRUCT e o NIfTI da mesma série, com as máscaras abertas só quando alguém as pede."""

    def __init__(self, ds, pasta, uid, nomes, unioes, log):
        import radai_estudo_formato as F
        from radai_geom import Grade
        self.ds, self.pasta, self.uid, self.unioes, self.log = ds, str(pasta), str(uid), unioes or {}, log or (lambda _t: None)
        self.estudo = F.abrir(pasta, uid)
        self.forma, self.grade = F._forma(self.estudo.geo), Grade(self.estudo.geo["spacing"])
        self.ml = self.grade.volume_voxel_mm3 / 1000
        self.no_arquivo = [str(r.ROIName).strip() for r in ds.get("StructureSetROISequence", ())]
        self.nome_de = {str(k): str(n).strip() for k, n in dict((nomes or {}).get("chaves") or {}).items()
                        if str(n).strip() in self.no_arquivo}
        com_chave = set(self.nome_de.values())
        self.nome_de.update({n: n for n in self.no_arquivo if n not in com_chave and n not in self.nome_de})
        self.origem = {str(k): str(v) for k, v in dict((nomes or {}).get("origem") or {}).items()}
        self._do_estudo = {str(e.get("chave") or e["nome"]): e for e in self.estudo.estruturas}
        self.editadas, self.aneis, self.mudadas, self._codigo, self._antes, self._corpo = {}, {}, {}, {}, {}, None
        self._abrir_editadas()

    def _abrir_editadas(self):
        from radai_estudo_export import _pacote
        por_camada = {}
        for chave, e in self._do_estudo.items():
            if e.get("editada"):
                por_camada.setdefault(e["camada"], {})[e["rotulo"]] = self._chave_no_arquivo(chave, e)
        for c, quais in sorted(por_camada.items()):
            camada = self.estudo.ler(c)
            for e in camada.estruturas:
                chave = quais.get(e["rotulo"])
                if chave is None or e["caixa"] is None:
                    continue
                self.editadas[chave] = camada.mascara(e)
                if not e["alterada"] and e["traco"][1]:
                    self.aneis[chave] = _pacote(camada.aneis(e))
            del camada

    def _chave_no_arquivo(self, chave, item):
        """A chave do motor; sem ela, a da estrutura de mesmo nome neste arquivo."""
        if chave in self.nome_de or not item.get("nome"):
            return chave
        return next((k for k, n in self.nome_de.items() if n == str(item["nome"]).strip()), chave)

    def do_codigo(self, chave):
        """A máscara que está no arquivo, como o código a desenhou; None quando ela não faz parte dele."""
        import engine
        if chave not in self.nome_de:
            return None
        if chave not in self._codigo:
            nome = next(str(r.ROIName) for r in self.ds.StructureSetROISequence if str(r.ROIName).strip() == self.nome_de[chave])
            self._codigo[chave] = engine._raster_do_dataset(self.ds, self.estudo.geo["headers"], None, self.forma, (nome,), None)[nome]
        return self._codigo[chave]

    def original(self, chave):
        """A do código para uma corrigida: a deste arquivo ou, quando ela não foi pedida, a da última entrega guardada."""
        if chave not in self._antes:
            m = self.do_codigo(chave)
            self._antes[chave] = do_codigo(self.pasta, self.uid, chave) if m is None else m
        return self._antes[chave]

    def mascara(self, chave):
        """A de agora: a corrigida, a refeita, a do arquivo ou a do NIfTI, nesta ordem."""
        for onde in (self.mudadas, self.editadas):
            if chave in onde:
                return onde[chave]
        m = self.do_codigo(chave)
        if m is None and chave in self._do_estudo:
            e = self._do_estudo[chave]
            camada = self.estudo.ler(e["camada"])
            m = next((camada.mascara(i) for i in camada.estruturas if i["rotulo"] == e["rotulo"]), None)
            self._codigo[chave] = m
        return m

    def nome(self, chave):
        return self.nome_de.get(chave) or str(self._do_estudo.get(chave, {}).get("nome") or chave)



    def _unir(self, antiga, partes, menos=()):
        """A união refeita, ou None quando sobra um pedaço que não se sabe de quem é."""
        import engine
        import radai_geom
        achadas = {k: m for k, m in ((k, self.mascara(k)) for k in partes) if m is not None and m.any()}
        if not achadas:
            return None
        nova = engine._uniao_compacta([engine._compacta_booleana(m) for m in achadas.values()], self.forma)
        conhecidas = [nova] + [engine._compacta_booleana(m) for m in (self.original(k) for k in self.editadas if k in achadas)
                               if m is not None]
        corrigida_sem_original = any(k in self.editadas and self.original(k) is None for k in achadas)
        if len(achadas) < len(set(partes)) or not corrigida_sem_original:
            perto = radai_geom.expandir(engine._uniao_compacta(conhecidas, self.forma).cheia(), 3.0, self.grade)
            sobra = engine._diferenca_compacta(engine._compacta_booleana(antiga), engine.MascaraCompacta.de(perto))
            if float(sobra.sum()) * self.ml > SOBRA_ML:
                return None
        for k in menos:
            m = self.mascara(k)
            if m is not None:
                nova = engine._diferenca_compacta(nova, engine._compacta_booleana(m))
        return nova

    def _sem(self, chave, corrigidas, margem=None):
        """A estrutura sem o que as corrigidas ocupam. Devolve ela e se algum voxel saiu."""
        import engine
        antiga = engine._compacta_booleana(self.mascara(chave))
        nova = antiga
        for k in corrigidas:
            nova = engine._diferenca_compacta(nova, engine._compacta_booleana(self.editadas[k]))
        if margem is not None:
            fora = margem({k: self.editadas[k].cheia() for k in corrigidas}, self.grade)
            if fora is not None:
                nova = engine._diferenca_compacta(nova, engine.MascaraCompacta.de(fora))
        return nova, int(nova.sum()) != int(antiga.sum())

    def _encolheu(self, chave):
        import engine
        antes = self.original(chave)
        if antes is None:
            return True
        saiu = engine._diferenca_compacta(engine._compacta_booleana(antes), engine._compacta_booleana(self.editadas[chave]))
        return float(saiu.sum()) * self.ml > SOBRA_ML

    def _contorno_do_paciente(self, mascara, mm):
        """O contorno do paciente nos cortes em volta de `mascara`, lido da imagem."""
        import pydicom
        import radai_skin
        zs = np.flatnonzero(np.asarray(mascara).any(axis=(1, 2)))
        folga = int(np.ceil(mm / self.grade.spacing[0])) + 5
        a, b = max(0, int(zs[0]) - folga), min(self.forma[0], int(zs[-1]) + folga + 1)
        if self._corpo is None or not (self._corpo[0] <= a and self._corpo[1] >= b):
            volume = np.empty((b - a,) + self.forma[1:], np.float32)
            for i, arquivo in enumerate(self.estudo.geo["files"][a:b]):
                ds = pydicom.dcmread(str(arquivo), force=True)
                volume[i] = ds.pixel_array * float(ds.get("RescaleSlope", 1) or 1) + float(ds.get("RescaleIntercept", 0) or 0)
            corpo = radai_skin.contorno_externo(volume, self.grade)
            if corpo is None:
                return None
            self._corpo = (a, b, np.asarray(corpo, bool))
        a, b, corpo = self._corpo
        inteiro = np.zeros(self.forma, bool)
        inteiro[a:b] = corpo
        return inteiro

    def _do_protocolo(self, chave, receita):
        """A união ou a margem que a pessoa montou no protocolo dela, feita de novo."""
        import radai_derivadas
        derivada, de = receita.get("derivada"), list(receita.get("de") or ())
        if not derivada:
            return self._unir(self.do_codigo(chave), de)
        partes = [self.mascara(k) for k in de]
        if any(m is None for m in partes):
            return None
        base = np.zeros(self.forma, bool)
        for m in partes:
            base |= np.asarray(m, bool)
        if not base.any():
            return None
        fora_mm = max(float(derivada.get(k) or 0) for k in ("mm", "de_mm", "ate_mm"))
        roi = next(r for r in self.ds.StructureSetROISequence if str(r.ROIName).strip() == self.nome_de[chave])
        corpo = None
        if fora_mm > 0 and "Limitada ao contorno do paciente" in str(roi.get("ROIDescription", "")):
            corpo = self._contorno_do_paciente(base, fora_mm)
            if corpo is None:
                return None
        return radai_derivadas.mascara(base, derivada, self.grade, corpo)

    def derivadas(self):
        """Refaz o que dá e diz o resto: {chave: máscara} em `mudadas`, {chave: corrigidas que a mudaram} e as que ficaram."""
        import engine
        import radai_constructs
        from radai_study_modelos import PRV_DA
        por_causa, ficaram = {}, {}
        construcao = {saida: (c, spec) for c in engine.CONSTRUCOES for saida, spec in c["saidas"].items()}

        def tentar(chave, causas, conta):
            try:
                nova = conta()
            except MemoryError:
                nova = None
            except Exception as erro:
                self.log("a estrutura derivada %s ficou com a do codigo (%s)" % (self.nome(chave), type(erro).__name__))
                nova = None
            if nova is None or not nova.any():
                ficaram[chave] = causas
            else:
                self.mudadas[chave], por_causa[chave] = engine._compacta_booleana(nova), causas

        chaves = [k for k in self.nome_de if k not in self.editadas]
        for chave in chaves:
            partes, menos = engine.COMPOSTOS.get(chave, ()), engine.COMPOSTOS_MENOS.get(chave, ())
            if chave == "lungs":
                partes = ("lung_left", "lung_right")
            causas = [k for k in self.editadas if k in partes or k in menos]
            if causas:
                tentar(chave, causas, lambda: self._unir(self.do_codigo(chave), partes, menos))
        for chave in chaves:
            if chave in por_causa or chave in ficaram:
                continue
            c, spec = construcao.get(chave, ({}, {}))
            usa = [k for k in self.editadas if _casa(k, c.get("exige")) or (chave.startswith("ChestWall") and _casa(k, ("rib_", "ribs_")))]
            drenagem = VIZINHOS_DA_DRENAGEM.get(self.origem.get(chave, ""))
            usa += [k for k in self.editadas if drenagem and _casa(k, drenagem) and k not in usa]
            vizinhas = [k for k in self.editadas if _casa(k, spec.get("recortar_por")) and k not in usa]
            if chave == PRV_DA:
                if "heart" in self.editadas:
                    tentar(chave, ["heart"], lambda: engine._intersecao_compacta(
                        engine._compacta_booleana(self.do_codigo(chave)), engine._compacta_booleana(self.editadas["heart"])))
            elif usa:
                ficaram[chave] = usa
            elif vizinhas:
                margem = radai_constructs.margem_dos_vizinhos_da_bag if chave == "bag_bowel_oar" else None
                nova, mudou = self._sem(chave, vizinhas, margem)
                if mudou and nova.any():
                    self.mudadas[chave], por_causa[chave] = nova, vizinhas
                # GUARDA: órgão que encolheu deixa um vão que só a construção inteira sabe preencher; dizer que ela ficou como estava.
                elif any(self._encolheu(k) for k in vizinhas):
                    ficaram[chave] = vizinhas
        for chave in chaves:
            receita = self.unioes.get(chave[len(engine.PREFIXO_DA_UNIAO):]) if chave.startswith(engine.PREFIXO_DA_UNIAO) else None
            causas = [k for k in (receita or {}).get("de") or () if k in self.editadas or k in self.mudadas]
            if causas:
                tentar(chave, causas, lambda: self._do_protocolo(chave, receita))
        return por_causa, ficaram



    def tracar(self, chaves):
        """{chave: ContourSequence} das corrigidas e das refeitas, pelo mesmo gravador das entregas."""
        import engine
        import pydicom
        import radai_sets
        curtos = {"C%d" % n: k for n, k in enumerate(chaves, 1)}
        vazia = engine.MascaraCompacta(self.forma, None, None)
        masks = {n: vazia if k in self.aneis else self.mudadas.get(k, self.editadas.get(k)) for n, k in curtos.items()}
        cortes = self.estudo.geo["headers"]
        rt, _gravadas = engine.build_rtstruct(
            self.pasta, masks, rotulo=radai_sets.ROTULO_DO_ESTUDO, modalidade=self.estudo.texto["modalidade"], suavizar_mm=0,
            derivar=False, descontar=False, nomes_por_roi={n: n for n in curtos}, cores_por_roi={n: [255, 190, 64] for n in curtos},
            observacoes={}, aneis_prontos={n: self.aneis[k] for n, k in curtos.items() if k in self.aneis}, aneis_literais=True,
            # GUARDA: o corte do traço é contado na ordem destes cabeçalhos; relidos pelo motor, eles poderiam vir na ordem inversa.
            cabecalhos_rt=dict(imagens=cortes, meio=(0., cortes[len(cortes) // 2], None)), log=None)
        try:
            ds = pydicom.dcmread(str(rt))
        finally:
            shutil.rmtree(os.path.dirname(rt), ignore_errors=True)
        nomes = {int(r.ROINumber): str(r.ROIName) for r in ds.StructureSetROISequence}
        return {curtos[nomes[int(c.ReferencedROINumber)]]: c.ContourSequence for c in ds.ROIContourSequence
                if c.get("ContourSequence") and nomes.get(int(c.ReferencedROINumber)) in curtos}

    def escrever(self, chave, contornos, curta, nota):
        """Os contornos novos, quando há, e o aviso na descrição da estrutura."""
        import radai_sets
        from radai_entrega_pronta import _como_no_arquivo
        roi = next(r for r in self.ds.StructureSetROISequence if str(r.ROIName).strip() == self.nome_de[chave])
        numero = int(roi.ROINumber)
        if contornos is not None:
            next(c for c in self.ds.ROIContourSequence if int(c.ReferencedROINumber) == numero).ContourSequence = contornos
            if "ROIVolume" in roi:
                del roi.ROIVolume
        if curta:
            roi.ROIGenerationDescription = _como_no_arquivo(self.ds, curta)[:64]
        nota = _como_no_arquivo(self.ds, nota)
        antes = str(roi.get("ROIDescription") or "")
        roi.ROIDescription = (antes[:max(0, 1022 - len(nota))].rstrip() + radai_sets.ANTES_DA_NOTA + nota)[:1024].strip()
        for o in self.ds.get("RTROIObservationsSequence", ()):
            if int(o.ReferencedROINumber) == numero:
                o.ROIObservationDescription = (nota + " " + str(o.get("ROIObservationDescription") or ""))[:1024].strip()


def no_dataset(ds, pasta, uid, nomes=None, unioes=None, log=None):
    """Põe em `ds` as estruturas corrigidas da série e refaz as que dependem delas. Devolve o resumo; None se nada mudou."""
    if not quantas(pasta, uid):
        return None
    caso = _Caso(ds, pasta, uid, nomes, unioes, log)
    if not caso.editadas:
        return None
    por_causa, ficaram = caso.derivadas()
    entram = [k for k in caso.editadas if k in caso.nome_de]
    if not entram and not por_causa and not ficaram:
        return None
    feito = caso.tracar(entram + list(por_causa)) if entram or por_causa else {}
    fora = vazio()
    for k in entram:
        if k not in feito:
            fora["do_codigo"].append(caso.nome(k))
            continue
        caso.escrever(k, feito[k], "Corrigida à mão no Click AI Studio",
                      "Corrigida à mão no Click AI Studio e usada no lugar do contorno automático. Rascunho sujeito a revisão médica.")
        fora["entraram"].append(caso.nome(k))
    for k, causas in list(por_causa.items()) + list(ficaram.items()):
        delas = ", ".join(caso.nome(c) for c in causas[:6]) + (" e outras" if len(causas) > 6 else "")
        if k in feito:
            caso.escrever(k, feito[k], "Refeita com estrutura corrigida à mão",
                          "Refeita com a correção à mão de %s. Rascunho sujeito a revisão médica." % delas)
            fora["refeitas"].append(caso.nome(k))
        else:
            caso.escrever(k, None, "",
                          "Desenhada antes da correção à mão de %s, e não refeita. Conferir. Rascunho sujeito a revisão médica." % delas)
            fora["do_codigo"].append(caso.nome(k))
    if log:
        log("corrigidas a mao: %d no lugar da do codigo, %d refeitas, %d derivadas com a do codigo"
            % tuple(len(fora[k]) for k in LISTAS))
    return fora


class Corretor:
    """Chamado com o RTSTRUCT que vai ser gravado: devolve o arquivo com as corrigidas, ou o mesmo quando não há nenhuma.

    `resumo` junta o que entrou, `originais` guarda a cópia do código por destino, e `fechar` apaga os temporários."""

    def __init__(self, serie, protocolo=None, log=None):
        self.pasta, self.uid, self.log = str(serie["pasta"]), str(serie["uid"]), log or (lambda _t: None)
        self.protocolo, self.resumo, self.originais, self._temp = protocolo, vazio(), {}, None

    def __call__(self, rt, alvo, nomes):
        # GUARDA: arquivo sem as chaves de quem o fez é o de comparação entre redes; nele a corrigida entraria no lugar errado.
        if not nomes or not quantas(self.pasta, self.uid):
            return rt
        import engine
        import pydicom
        try:
            ds = pydicom.dcmread(str(rt))
            feito = no_dataset(ds, self.pasta, self.uid, nomes, unioes_do_protocolo(self.protocolo), self.log)
            if not feito:
                return rt
            self._temp = self._temp or tempfile.mkdtemp(prefix="radai_corrigidas_")
            n = len(self.originais)
            novo, codigo = (os.path.join(self._temp, "%s_%d.dcm" % (q, n)) for q in ("corrigida", "codigo"))
            sintaxe = ds.file_meta.TransferSyntaxUID
            engine.gravar_dicom_em_fluxo(ds, novo, implicit_vr=sintaxe.is_implicit_VR, little_endian=sintaxe.is_little_endian)
            shutil.copy2(str(rt), codigo)
        except engine.Cancelado:
            raise
        except Exception as erro:
            # GUARDA: a entrega não cai por causa da correção, mas a pessoa precisa saber que saiu a do código.
            self.log("as estruturas corrigidas a mao nao entraram (%s): %s" % (type(erro).__name__, str(erro)[:160]))
            _somar(self.resumo, {"do_codigo": self._nomes_das_editadas(nomes)})
            return rt
        self.originais[os.path.normcase(os.path.abspath(str(alvo)))] = codigo
        _somar(self.resumo, feito)
        return novo

    def _nomes_das_editadas(self, nomes):
        import radai_estudo_formato as F
        chaves = dict((nomes or {}).get("chaves") or {})
        try:
            return [str(chaves.get(e["chave"]) or e["nome"]) for e in F.abrir(self.pasta, self.uid).estruturas
                    if e.get("editada") and (e["chave"] in chaves or e["nome"] in chaves.values())]
        except Exception:
            return []

    def original(self, caminho):
        """A cópia do que o código desenhou para este destino; o próprio destino quando nada foi trocado."""
        return self.originais.get(os.path.normcase(os.path.abspath(str(caminho))), caminho)

    def feito(self):
        return self.resumo if any(self.resumo.values()) else None

    def fechar(self):
        if self._temp:
            shutil.rmtree(self._temp, ignore_errors=True)
            self._temp = None


def da_serie(serie, protocolo=None, log=None):
    """O corretor desta execução, ou None quando a entrega é a do código."""
    return Corretor(serie, protocolo, log) if pedidas(serie) and quantas(serie["pasta"], serie["uid"]) else None




def do_codigo(pasta, uid, chave, nome=""):
    """A máscara da estrutura como o código a desenhou na última entrega guardada, ou None."""
    import gzip
    import json
    import engine
    import pydicom
    from types import SimpleNamespace
    import radai_estudo_formato as F
    import radai_guarda
    raiz = os.path.join(radai_guarda.base(pasta, uid), "entregas")
    try:
        pastas = sorted((os.path.join(raiz, n) for n in os.listdir(raiz) if not n.startswith("_")), key=os.path.getmtime, reverse=True)
    except OSError:
        return None
    geo = None
    for uma in pastas:
        try:
            with open(os.path.join(uma, radai_guarda.FICHA), encoding="utf-8") as f:
                dados = json.load(f)
            procurado = ((dados.get("nomes") or {}).get("chaves") or {}).get(chave) or (nome if not chave else "")
            if not procurado:
                continue
            geo = geo or F.serie(pasta, uid)
            imagem = dados.get("imagem")
            if (imagem.get("cortes_soma") if isinstance(imagem, dict) else imagem) != F._soma_dos_cortes(geo):
                continue
            with gzip.open(os.path.join(uma, radai_guarda.ENTREGA), "rb") as f:
                ds = pydicom.dcmread(f)
            roi = next((r for r in ds.StructureSetROISequence if str(r.ROIName).strip() == str(procurado).strip()), None)
            if roi is None:
                continue
            so = SimpleNamespace(StructureSetROISequence=[roi], ROIContourSequence=[
                c for c in ds.ROIContourSequence if int(c.ReferencedROINumber) == int(roi.ROINumber)])
            m = engine._raster_do_dataset(so, geo["headers"], None, F._forma(geo), (str(roi.ROIName),), None)[str(roi.ROIName)]
            if m.any():
                return m
        except (OSError, ValueError, KeyError, AttributeError, StopIteration):
            continue
    return None
