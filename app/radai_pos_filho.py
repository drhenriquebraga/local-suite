"""Acabamento em processo descartável. Somente as matrizes são mapeadas em disco."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

_ATIVOS = {}
_TRAVA = threading.Lock()


def cancelar(uid=None):
    with _TRAVA:
        processos = [r for caso, r in _ATIVOS.items() if uid is None or caso == uid]
        for processo, sinal in processos:
            sinal.set()
            if processo.poll() is None:
                processo.kill()
        return bool(processos)

PREFIXO = "LOCAL_SUITE_POS "
ATRIBUTOS = ("meta_do_full", "rois_do_study", "gravados", "tamanhos_publicados", "lados", "nomes_da_entrega", "drenagens_mama")


class TransporteIndisponivel(Exception):
    pass


class Mapas:
    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.matrizes = {}
        self.donos = {}
        self.bytes = 0

    def preparar(self, valor):
        import numpy as np
        import engine
        import radai_geom
        import radai_hnlnl
        import radai_motores_full
        if isinstance(valor, np.ndarray):
            if valor.dtype.hasobject:
                raise TransporteIndisponivel("matriz de objetos")
            key = id(valor)
            if key not in self.matrizes:
                self.matrizes[key] = valor
                self.bytes += valor.nbytes
            return ["matriz", str(key)]
        if isinstance(valor, np.generic):
            return self.preparar(valor.item())
        if type(valor) is engine.MascaraCompacta:
            return ["compacta",list(valor.shape),self.preparar(valor.caixa),self.preparar(valor._sub),self.preparar(valor.aneis)]
        from radai_v9_motores import VentriculoPendente
        if type(valor) is VentriculoPendente:
            opcoes = valor.opcoes_portateis()
            return self.preparar(dict(valor)) if opcoes is None else ["ve_pendente",self.preparar(opcoes)]
        if type(valor) is engine.MasksCruas:
            self.donos[id(valor)] = valor
            return ["rotulos", str(id(valor)), self.preparar(valor._arr), valor._nomes,
                    sorted(valor._consultadas), self.preparar(valor._caixas), self.preparar(valor.no_nodulo)]
        if type(valor) is radai_geom.Grade:
            return ["grade", valor.spacing, valor.sentido, valor.z0]
        if isinstance(valor,slice):
            return ["slice", valor.start, valor.stop, valor.step]
        if type(valor) in (dict, radai_hnlnl.NiveisDaSerie, radai_motores_full.Extras):

            extra = self.preparar(vars(valor)) if type(valor) is not dict else None
            return [type(valor).__name__, [(self.preparar(k), self.preparar(v)) for k,v in valor.items()], extra]
        if type(valor) in (list,tuple,set,frozenset):
            return [type(valor).__name__, [self.preparar(v) for v in valor]]
        if isinstance(valor,Path):
            return ["path", str(valor)]
        if valor is None or type(valor) in (str,int,float,bool):
            return valor
        raise TransporteIndisponivel(type(valor).__name__)

    def gravar(self):
        import numpy as np
        if self.bytes + 1024**3 > shutil.disk_usage(self.pasta).free:
            raise TransporteIndisponivel("espaço local para as grades")
        for identidade, matriz in self.matrizes.items():
            np.save(str(self.pasta / ("%d.npy"%identidade)), matriz, allow_pickle=False)

    def ler(self, desc):
        if not isinstance(desc, list):
            return desc
        tipo = desc[0]
        if tipo == "matriz":
            import numpy as np
            if not desc[1].isdigit():
                raise ValueError("identificador inválido")
            if desc[1] not in self.matrizes:

                self.matrizes[desc[1]] = np.load(str(self.pasta / (desc[1]+".npy")), mmap_mode="c", allow_pickle=False)
            return self.matrizes[desc[1]]
        if tipo == "compacta":
            import engine
            obj = engine.MascaraCompacta(tuple(desc[1]),self.ler(desc[2]),self.ler(desc[3]))
            obj.aneis = self.ler(desc[4])
            return obj
        if tipo == "ve_pendente":
            from radai_v9_motores import VentriculoPendente
            return VentriculoPendente(None,None,self.ler(desc[1]),None,None)
        if tipo == "rotulos":
            import engine
            obj = engine.MasksCruas.__new__(engine.MasksCruas)
            obj._arr, obj._nomes = self.ler(desc[2]), desc[3]
            obj._consultadas, obj._caixas = set(desc[4]), self.ler(desc[5])
            obj.no_nodulo = self.ler(desc[6])
            self.donos[desc[1]] = obj
            return obj
        if tipo == "grade":
            from radai_geom import Grade
            return Grade(*desc[1:])
        if tipo == "slice":
            return slice(*desc[1:])
        if tipo == "path":
            return Path(desc[1])
        if tipo in ("dict", "NiveisDaSerie", "Extras"):
            from radai_hnlnl import NiveisDaSerie
            from radai_motores_full import Extras
            obj={"dict":dict,"NiveisDaSerie":NiveisDaSerie,"Extras":Extras}[tipo]()
            obj.update((self.ler(k),self.ler(v)) for k,v in desc[1])
            if desc[2] is not None:
                vars(obj).update(self.ler(desc[2]))
            return obj
        formas={"list":list,"tuple":tuple,"set":set,"frozenset":frozenset}
        return formas[tipo](self.ler(v) for v in desc[1])


def _resumir(dado):
    """A saída pela tubulação carrega só metadados, nunca máscaras ou pixels."""
    if isinstance(dado, (tuple,set,frozenset)):
        return list(dado)
    if isinstance(dado,Path):
        return str(dado)
    import numpy as np
    if isinstance(dado,np.generic):
        return dado.item()
    raise TypeError(type(dado).__name__)


def no_executor_da_serie(fn):
    from functools import wraps
    from inspect import signature
    @wraps(fn)
    def despachar(saida, cruas, *args, **kwargs):
        uid = getattr(saida, "uid_execucao", None)
        if uid is None:
            return fn(saida, cruas, *args, **kwargs)
        if args:
            pedido = signature(fn).bind(saida, cruas, *args, **kwargs).arguments
            kwargs = {k:v for k,v in pedido.items() if k not in ("self", "cruas")}
        return executar(saida, cruas, uid_execucao=uid, _local=fn.__get__(saida), **kwargs)
    return despachar


def _abrir_filho(erros, *argumentos):
    import radai_dedicado
    import radai_devices
    calmo = radai_devices.sem_pressa()
    dedicado = "1" if radai_dedicado.sinalizacao()[0] and not calmo else "0"
    janela = getattr(subprocess,"CREATE_NO_WINDOW",0)
    if calmo:
        janela |= getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)
    return subprocess.Popen(
        [sys.executable,"-B",str(Path(__file__).resolve()),*map(str,argumentos)],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=erros,text=True,
        encoding="utf-8",errors="replace",creationflags=janela,
        env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
                 RADAI_INFERENCIA_FILHA_DEDICADA=dedicado,
                 RADAI_INFERENCIA_FILHA_SEM_PRESSA="1" if calmo else "0"))


def _conjuntos_do_estudo(raiz):
    try:
        return set(os.listdir(raiz))
    except OSError:
        return set()


def _limpar_estudo_interrompido(raiz, antes):
    """Quem é derrubado não apaga o conjunto que montava. O que `atual.json` aponta é estudo inteiro e fica."""
    import radai_estudo_formato as formato
    try:
        atual = formato._atual(raiz)["conjunto"]
    except (formato.Recusa, OSError):
        atual = None
    for nome in _conjuntos_do_estudo(raiz) - antes - {atual, "atual.json"}:
        caminho = os.path.join(raiz, nome)
        if os.path.isdir(caminho):
            formato._apagar(caminho)
        else:
            try:
                os.remove(caminho)
            except OSError:
                pass
    if not _conjuntos_do_estudo(raiz):
        try:
            os.rmdir(raiz)
        except OSError:
            pass


def _anotar_lados(fontes, lados):
    """Escreve o pedido de conferir o lado na observação de cada estrutura: o cartão da fila some, e o estudo fica com o aviso."""
    import pydicom
    import radai_lado
    for fonte in fontes if lados else ():
        ds, mudou = pydicom.dcmread(fonte["rt"]), False
        nomes = {int(r.ROINumber): str(r.ROIName) for r in ds.StructureSetROISequence}
        for o in ds.RTROIObservationsSequence:
            # GUARDA: o aviso das drenagens e o da cóclea já vêm na observação; só o do lado tem distância.
            dela = [a for a in lados if "mm" in a and nomes.get(int(o.ReferencedROINumber)) in a["nomes"]]
            if dela:
                aviso, antes = (radai_lado.linha(dela) + ".")[:1024], str(o.get("ROIObservationDescription") or "")
                o.ROIObservationDescription = (antes[:max(0, 1023 - len(aviso))] + " " + aviso).strip()
                mudou = True
        if mudou:
            ds.save_as(fonte["rt"])


def montar_estudo(pedido, log=None):
    """`radai_estudo_formato.gravar` com os argumentos do pedido, que traz também `lados`, os avisos de `radai_lado.conferir`."""
    import radai_estudo_formato as formato
    argumentos = dict(pedido)
    _anotar_lados(pedido["fontes"], argumentos.pop("lados", ()))
    return formato.gravar(log=log, **argumentos)


def gravar_estudo(uid_execucao, pedido, log=None, cancelado=None):
    """`montar_estudo(pedido)` num processo próprio, que devolve a memória ao fim e que `cancelar` derruba."""
    import engine
    import radai_estudo_formato as formato
    log = log or (lambda _m: None)
    raiz = formato.base(pedido["pasta"], pedido["uid"])
    antes = _conjuntos_do_estudo(raiz)
    terminou = False
    with tempfile.TemporaryDirectory(prefix="suite_estudo_") as pasta:
        manifesto, err = Path(pasta)/"pedido.json", Path(pasta)/"erro.txt"
        manifesto.write_text(json.dumps(pedido, ensure_ascii=True), encoding="utf-8")
        resultado, recusa, cancelamento = None, None, threading.Event()
        try:
            with err.open("wb") as erros, _abrir_filho(erros, manifesto, "estudo") as filho:
                with _TRAVA:
                    _ATIVOS[uid_execucao] = (filho, cancelamento)
                if cancelado and cancelado():
                    cancelar(uid_execucao)
                try:
                    for linha in filho.stdout:
                        if not linha.startswith(PREFIXO):
                            log(linha.rstrip())
                            continue
                        tipo, valor = json.loads(linha[len(PREFIXO):])
                        if tipo == "log":
                            log(valor)
                        elif tipo == "pronto":
                            resultado = valor
                        elif tipo == "recusa":
                            recusa = formato.Recusa(*valor)
                        elif tipo == "disco":
                            recusa = OSError(*valor)
                        elif tipo == "falha":
                            recusa = (MemoryError(valor[1]) if valor[0] == "MemoryError"
                                      else RuntimeError("Estudo anatômico: %s: %s" % tuple(valor)))
                    rc = filho.wait()
                finally:
                    with _TRAVA:
                        if _ATIVOS.get(uid_execucao, (None,))[0] is filho:
                            del _ATIVOS[uid_execucao]
                    if filho.poll() is None:
                        filho.kill()
                        filho.wait()
            # GUARDA: com a confirmação, o estudo já está publicado; interromper depois dela não o desfaz.
            if resultado is None and cancelamento.is_set():
                raise engine.Cancelado("Gravação do estudo interrompida pelo operador.")
            if recusa is not None:
                raise recusa
            if resultado is None:
                raise RuntimeError("O processo do estudo terminou sem confirmar a gravação (%d). %s"
                                   % (rc, err.read_text(encoding="utf-8", errors="replace")[-800:]))
            terminou = True
        finally:
            if not terminou:
                _limpar_estudo_interrompido(raiz, antes)
    return resultado


def executar(saida, cruas, uid_execucao=None, _local=None, **kwargs):
    import engine
    import radai_cache_tasks as cache
    import radai_guarda
    local = _local or saida.full_e_oar
    if (getattr(saida, "engine", None) is not engine or getattr(saida, "devolver_mascaras", False)
            or getattr(saida.full_e_oar, "__module__", "") != "radai_output"):
        return local(cruas, **kwargs)
    if not cache.conferir_pasta(tempfile.gettempdir())[0]:
        return local(cruas, **kwargs)
    with tempfile.TemporaryDirectory(prefix="suite_pos_") as pasta:
        mapas=Mapas(pasta)
        estado=cache._MOTORES.get()

        dados=dict(stage=saida.stage, destino=saida.destino, nome=saida.rs_name,
                   versao=saida.versao, tasks=list(saida.tasks), suavizar=saida.suavizar_mm,
                   modalidade=saida.modalidade, cache=cache.armado(), guarda=radai_guarda.serie_em_curso(),
                   motores={k:sorted(v) if k=="fontes_v9" else v for k,v in (estado or {}).items() if k!="ref"} if estado else None)
        try:
            dados.update(cruas=mapas.preparar(cruas), argumentos=mapas.preparar(kwargs),
                         grade=mapas.preparar(saida._grade))
            mapas.gravar()
            manifesto=Path(pasta)/"pedido.json"
            manifesto.write_text(json.dumps(dados,ensure_ascii=True),encoding="utf-8")
        except (OSError, TransporteIndisponivel) as exc:
            saida.log("Acabamento no processo atual (%s)." % exc)
            return local(cruas, **kwargs)
        saida.log("Acabamento em processo separado, %.1f MiB de mapas locais." % (mapas.bytes/1048576))
        err=Path(pasta)/"erro.txt"
        with err.open("wb") as erros, _abrir_filho(erros, manifesto) as filho:
            resultado=None
            cancelamento = threading.Event()
            if uid_execucao:
                with _TRAVA:
                    _ATIVOS[uid_execucao] = (filho, cancelamento)
            try:
                for linha in filho.stdout:
                    if not linha.startswith(PREFIXO):
                        saida.log(linha.rstrip())
                        continue
                    tipo,valor=json.loads(linha[len(PREFIXO):])
                    if tipo=="log":
                        saida.log(valor)
                    elif tipo=="tarefa":
                        saida.informar_tarefa(*valor)
                    elif tipo=="erro_ve":
                        if hasattr(cruas.get("moose_lv"),"erro_do_filho"):
                            cruas["moose_lv"].erro_do_filho(valor)
                    elif tipo=="medida_ve":
                        import radai_records
                        radai_records.medir_task("moose_lv",**valor)
                    elif tipo=="entregar":
                        origem,alvo,nomes=valor
                        import radai_sets
                        alvos={os.path.abspath(saida._alvo(x["infixo"])) for x in radai_sets.POR_COD.values()}
                        if os.path.abspath(alvo) not in alvos:
                            raise ValueError("Destino do RTSTRUCT fora desta entrega.")
                        saida.a_publicar=nomes
                        try:
                            saida._gravar_arquivo(origem,alvo)
                        finally:
                            saida.a_publicar=None
                        filho.stdin.write("ok %d\n" % saida.tamanhos_publicados[os.path.abspath(alvo)])
                        filho.stdin.flush()
                    elif tipo=="estudo_cardiaco":
                        import radai_estudo_cardiaco
                        origem,uid=valor
                        try:
                            radai_estudo_cardiaco.publicar(Path(origem).read_bytes(),saida.destino,uid,saida.conferir_promocao)
                            resposta="ok"
                        except (OSError,RuntimeError,ValueError) as erro:
                            resposta=type(erro).__name__
                        filho.stdin.write(resposta+"\n")
                        filho.stdin.flush()
                    elif tipo=="pronto":
                        resultado=valor
                    elif tipo=="falha":
                        if valor[0]=="MemoryError":
                            raise MemoryError(valor[1])
                        motivo="Acabamento: %s: %s" % tuple(valor)
                        if valor[0]=="SemContornoSelecionado":
                            # GUARDA: nada a contornar pode ser resultado, e não falha; quem decide é quem chamou.
                            from radai_output import SemContornoSelecionado
                            raise SemContornoSelecionado(motivo)
                        raise RuntimeError(motivo)
                rc=filho.wait()
            finally:
                with _TRAVA:
                    if uid_execucao and _ATIVOS.get(uid_execucao, (None,))[0] is filho:
                        del _ATIVOS[uid_execucao]
                if filho.poll() is None:
                    filho.kill()
                    filho.wait()
            if cancelamento.is_set():
                raise engine.Cancelado("Acabamento interrompido pelo operador.")
            if rc or resultado is None:
                detalhe=err.read_text(encoding="utf-8",errors="replace")[-800:]
                raise RuntimeError("O processo de acabamento terminou sem confirmar a entrega (%d). %s"%(rc,detalhe))
        for k,v in resultado["atributos"].items():
            setattr(saida,k,v)
        saida.rotulos_para_cache=set()
        for key,campos in resultado["mapas"].items():
            dono=mapas.donos.get(int(key))
            if dono is not None:
                dono._consultadas.update(campos[0])
                saida.rotulos_para_cache.update((id(dono),k) for k in campos[1])
        if estado is not None:
            estado["usados"].update(resultado["usados"])
            estado.setdefault("fontes_v9",set()).update(resultado.get("fontes_v9", ()))
        return resultado["entrega"]


def _filho(manifesto):
    import engine
    import radai_output
    import radai_cache_tasks as cache
    import radai_job
    aviso_job = radai_job.armar_motor()
    def enviar(tipo,valor):
        print(PREFIXO+json.dumps([tipo,valor],default=_resumir,ensure_ascii=True),flush=True)
    def copiar(origem,alvo):
        enviar("entregar",(str(origem),str(alvo),getattr(saida,"a_publicar",None)))
        resposta=sys.stdin.readline().split()
        if len(resposta)!=2 or resposta[0]!="ok":
            raise RuntimeError("O dono da entrega encerrou.")
        return int(resposta[1])
    req=json.loads(manifesto.read_text(encoding="utf-8"))
    mapas=Mapas(manifesto.parent)
    saida=radai_output.Saida(engine, req["stage"],req["destino"], req["nome"],
            tasks=req["tasks"],versao=req["versao"],suavizar_mm=req["suavizar"],
            modalidade=req["modalidade"], grade=mapas.ler(req["grade"]),
            log=lambda m: enviar("log",m),copiar=copiar)
    saida.ao_progresso = lambda nome, estado: enviar("tarefa", (nome, estado))
    def levar_estudo(conteudo,uid):
        origem=manifesto.parent/"estudo_cardiaco.nii.gz"
        origem.write_bytes(conteudo)
        enviar("estudo_cardiaco",(str(origem),uid))
        resposta=sys.stdin.readline().strip()
        if resposta!="ok":
            raise RuntimeError(resposta or "o dono da entrega encerrou")
    saida.levar_estudo_cardiaco = levar_estudo
    if aviso_job:
        saida.log(aviso_job)
    estado=req["motores"]
    if estado is not None:
        estado["ref"]=None
        estado["fontes_v9"] = set(estado.get("fontes_v9", ()))
        cache._MOTORES.set(estado)
        cache.armar(req["cache"])
        if req.get("guarda"):
            import radai_guarda
            radai_guarda.armar(req["guarda"])
        if req["cache"] or estado["apenas_pos"] or req.get("guarda"):
            saida.serie_lida()
            cache.volume_dos_motores(getattr(saida,"_img_lida",None))
    cruas = mapas.ler(req["cruas"])
    from radai_v9_motores import VentriculoPendente, evento
    ve = cruas.get("moose_lv")
    if isinstance(ve,VentriculoPendente):
        def carregar_tc():
            saida.serie_lida()
            return getattr(saida,"_img_lida",None)
        def progresso_ve(tasks,etapa):
            for task in tasks:
                saida.informar_tarefa(task,etapa)
        opcoes = ve.opcoes_portateis()
        opcoes.update(log=saida.log,ao_medir=lambda task,**dados: enviar("medida_ve",dados))
        cruas["moose_lv"] = VentriculoPendente(carregar_tc,radai_output.cruas_da_base(cruas),
            opcoes,progresso_ve,lambda task,e: enviar("erro_ve",evento(task,e)))
    entrega=saida.full_e_oar(cruas, **mapas.ler(req["argumentos"]))
    destinos=getattr(saida,"rotulos_para_cache",())
    lidos={k:[sorted(v._consultadas), sorted(n for i,n in destinos if i==id(v))]
           for k,v in mapas.donos.items()}
    atributos={k:getattr(saida,k) for k in ATRIBUTOS if hasattr(saida,k)}
    enviar("pronto",dict(entrega=entrega,mapas=lidos,atributos=atributos,usados=cache.motores_usados(),fontes_v9=cache.participacoes_v9()))


def _filho_do_estudo(manifesto):
    import radai_job
    import radai_estudo_formato as formato
    def enviar(tipo,valor):
        print(PREFIXO+json.dumps([tipo,valor],default=_resumir,ensure_ascii=True),flush=True)
    aviso_job = radai_job.armar_motor()
    if aviso_job:
        enviar("log",aviso_job)
    try:
        enviar("pronto",montar_estudo(json.loads(manifesto.read_text(encoding="utf-8")),lambda m: enviar("log",m)))
    except formato.Recusa as erro:
        enviar("recusa",(erro.codigo,str(erro.detalhe)))
    except OSError as erro:
        enviar("disco",(erro.errno,str(erro.strerror)))


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    try:
        (_filho_do_estudo if sys.argv[2:]==["estudo"] else _filho)(Path(sys.argv[1]))
    except Exception as exc:
        print(PREFIXO+json.dumps(["falha",[type(exc).__name__,str(exc)]],ensure_ascii=True),flush=True)
        sys.exit(1)

