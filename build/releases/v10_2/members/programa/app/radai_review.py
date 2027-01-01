# -*- coding: utf-8 -*-
import os

VERSAO_REVISAO = "1.0"


def _num(v, padrao=0):
    try:
        return int(v)
    except Exception:
        return padrao


def _conjuntos_previstos(incluir_nv=True, incluir_cads=False,
                         incluir_hnlnl=False, elegivel_tx=False,
                         incluir_moose=False, origem="lote", por_serie=False,
                         tasks=(), incluir_ts=None, modos=None, series=()):
    """Cada série entrega um único RTSTRUCT. Um lote pode ter os dois destinos."""
    import radai_batch
    import radai_sets
    selecoes = [radai_batch.escolha_da_serie(s) for s in series] if origem != "vigia" else []
    estudos = [e for e in selecoes if e.get("estudo_anatomico")]
    alvos = {"full" if e["anatomia_geral_full"] else "oar" for e in selecoes if e not in estudos} or (set() if estudos else {"oar"})
    return [{"cod": "estudo", "nome": u"Estudo Anatômico", "infixo": u"NIfTI", "sai": True,
             "porque": "", "entregue": True}] * bool(estudos) + [{"cod": cod, "nome": "RadAI_FULL" if cod == "full" else "RadAI_STUDY",
             "infixo": radai_sets.POR_COD[cod]["infixo"], "sai": True,
             "porque": "", "entregue": True} for cod in ("oar", "full") if cod in alvos]


_ULTIMOS_GANHOS = (None, [])


def _estacao(device="", n_series=1, n_tasks=1, usar_cache=False):
    global _ULTIMOS_GANHOS
    fora = {"memoria": {}, "disco": [], "ganhos": [], "erro": ""}
    try:
        import radai_cleaner as LP
        fora["memoria"] = LP.memoria_da_estacao()
        fora["disco"] = LP.espaco_em_disco(n_series=n_series, n_tasks=n_tasks)
        if not usar_cache:
            _ULTIMOS_GANHOS = (device, LP.ganhos_de_velocidade(device=device))
        anterior, ganhos = _ULTIMOS_GANHOS
        if anterior == device:
            fora["ganhos"] = ganhos
    except Exception as e:
        fora["erro"] = u"%s: %s" % (type(e).__name__, e)
    return fora


try:
    from radai_arranque import MIN_POR_MVOXEL_CPU
except Exception as _e:
    MIN_POR_MVOXEL_CPU = None
    _REGUA_FALTOU = u"%s: %s" % (type(_e).__name__, _e)
else:
    _REGUA_FALTOU = u""
FATOR_GPU = 0.06


def estimativa(n_series, n_tasks=1, device="", mvoxels=35.0):
    n_series = max(0, _num(n_series))
    try:
        n_tasks = max(1.0, float(n_tasks))
    except Exception:
        n_tasks = 1.0
    if MIN_POR_MVOXEL_CPU is None:
        _avisar_uma_vez("regua", u"[revisao] sem a regua de CPU do "
                        u"radai_arranque (%s): a estimativa sai em branco"
                        % _REGUA_FALTOU)
        return None, u"sem estimativa (a régua de CPU não carregou)"
    por_serie = MIN_POR_MVOXEL_CPU * float(mvoxels) * n_tasks
    if str(device or "").lower().startswith("cuda") or \
            str(device or "").lower() == "gpu":
        por_serie *= FATOR_GPU
    total = por_serie * n_series
    return int(round(total)) if total >= 1 else 0, _texto_do_tempo(total)


def _texto_do_tempo(total):
    if total < 1:
        return u"menos de um minuto"
    if total < 90:
        return u"~%d min" % int(round(total))
    return u"~%dh%02d" % (int(total // 60), int(total % 60))


def _neuro_das_series(series, device):
    """(segundos, tudo medido, tarefas, séries que dispensam a base) do NEURO RT que vai junto no Rodar agora."""
    import radai_batch
    import radai_neuro_rodar as neuro
    segundos, medido, tarefas, sem_base = 0, True, [], 0
    for s in series:
        try:
            e = radai_batch.escolha_da_serie(s)
            ligadas = radai_batch.neuro_da_escolha(e)
            sem_base += bool(ligadas) and radai_batch.sem_a_base(e)
        except Exception as erro:
            _avisar_uma_vez("neuro", u"[revisao] o tempo do NEURO RT ficou fora da conta (%s)" % type(erro).__name__)
            continue
        if ligadas:
            t = neuro.tempo(ligadas, device)
            segundos, medido = segundos + t["segundos"], medido and t["medido"]
            tarefas += [x for x in ligadas if x not in tarefas]
    return segundos, medido, tarefas, sem_base


_AVISADOS = set()


def _avisar_uma_vez(chave, texto):
    if chave in _AVISADOS:
        return
    _AVISADOS.add(chave)
    try:
        print(texto)
    except Exception:
        pass


def _estudos_da_fila(estudos):
    if not estudos:
        return []
    try:
        import radai_modes as _md
    except Exception as e:
        _avisar_uma_vez("estudos", u"[revisao] a linha dos estudos saiu da "
                        u"conferencia: radai_modes nao importou (%s: %s)"
                        % (type(e).__name__, e))
        return []
    estudos = dict(estudos)
    if "fast" in estudos:
        estudos["auto"] = int(estudos.get("auto") or 0) + int(estudos.pop("fast") or 0)
    _modos = {u"auto": u"AUTO", u"perso": u"PERSONALIZADO", _md.ESTUDO: u"Estudo Anatômico"}
    fora = []
    ordem = [u"auto", u"perso"] + [
        u"perso:%s" % p["cod"] for p in getattr(_md, "PROTOCOLOS", ())] + [
        u"perso3d:%s" % p["cod"] for p in getattr(_md, "PROTOCOLOS_3D", ())] + [
        u"-", u""]
    ordem += sorted(c for c in (estudos or {}) if c not in ordem)
    for cod in ordem:
        n = int((estudos or {}).get(cod) or 0)
        if not n:
            continue
        if cod == u"":
            rot = u"lista do chamador"
        elif cod == u"-":
            rot = u"só a base e as chaves ligadas"
        elif cod in _modos:
            rot = _modos[cod]
        elif cod.startswith(u"perso:"):
            import radai_axila, radai_pelve
            rot = ((getattr(_md, "PROT_POR_COD", {}).get(cod[6:]) or {})
                   .get("rotulo") or radai_pelve.rotulo(cod[6:]) or radai_axila.ETIQUETAS.get(cod[6:]) or cod[6:])
        elif cod.startswith(u"perso3d:"):
            rot = ((getattr(_md, "PROT_3D_POR_COD", {}).get(cod[8:]) or {})
                   .get("rotulo") or cod[8:])
        else:
            rot = cod
        fora.append({"cod": cod, "n": n, "rotulo": rot})
    return fora


def achados_declarados(series):
    fora = []
    try:
        import radai_sets as _rs
    except Exception:
        return fora
    for s in (series or ()):
        s = s or {}
        if s.get("achado_declarado") is not True or not s.get(
                "protocolo_proprio"):
            continue
        try:
            p = _rs.protocolo_proprio(s.get("protocolo_proprio"),
                                      s.get("modalidade") or "CT")
            achados = list(_rs.selecao_do_protocolo(p)["achados"]) if p \
                else []
        except Exception:
            achados = []
        if achados:
            fora.append({"uid8": str(s.get("uid") or "")[-8:],
                         "protocolo": u"%s" % (p.get("nome") or p.get("id")),
                         "tasks": achados})
    return fora


def montar(series, destino="", tasks=(), device="", suavizar_mm=1.5,
           incluir_nv=True, incluir_cads=False, incluir_hnlnl=False,
           incluir_moose=False,
           elegivel_tx=False, origem="lote", ocupado=None, estudos=None,
           problemas=None, incluir_ts=None, neuro=None):
    series = list(series or [])
    n = len(series)
    problemas = [dict(p) for p in (problemas or ()) if p]
    import radai_neuro_rodar as _nr
    neuro = [{"modelos": [u"%s" % m for m in (p.get("modelos") or ())][:16],
              **({"minutos": _nr.minutos(_nr.tempo_dos_modelos(p["ids"], device)["segundos"])}
                 if _nr.tempo_dos_modelos(p.get("ids") or (), device)["segundos"] else {})}
             for p in (neuro or ()) if isinstance(p, dict)]
    seg_neuro, neuro_medido, tarefas_neuro, sem_base = _neuro_das_series(series, device)
    # GUARDA: fila só de NEURO não tem formulário de TC; sem isto, a conferência
    # descreve o lote vazio com os modelos padrão de TC.
    so_neuro = not series and bool(neuro)
    try:
        import radai_tasks as _rt
        _recuo = tuple(_rt.PADRAO)
    except Exception:
        _recuo = ()
    if so_neuro:
        tasks = ()
        mins, txt = None, u""
    else:
        tasks = tuple(tasks) if tasks else (() if problemas or tarefas_neuro else _recuo)
        com_base = n - sem_base if tasks or not tarefas_neuro else 0
        mins, txt = estimativa(com_base, len(tasks), device)
    prontas = {"diretas": 0, "aproveitam": 0}
    if series and origem != "vigia":
        import radai_entrega_pronta
        previa = [p for p in radai_entrega_pronta.previa(series).values() if p["direto"] or p["prontas"]]
        prontas = {"diretas": sum(p["direto"] for p in previa), "aproveitam": sum(not p["direto"] for p in previa)}
        if previa:

            faltam = sum(len(p["faltam"]) for p in previa) + max(0, com_base - len(previa)) * max(1, len(tasks))
            mins, txt = estimativa(1, faltam, device) if faltam else (0, u"menos de um minuto")
        if seg_neuro and mins is not None:
            mins += _nr.minutos(seg_neuro)
            txt = _texto_do_tempo(mins)
    custo_3d = None
    if any(k.startswith("perso3d:") for k in (estudos or {})) and not problemas:
        from radai_batch import custo_das_tasks_3d, tasks_previstas
        custos = [custo_das_tasks_3d(tasks_previstas(s), device) for s in series]
        minutos = {k: sum(c["minutos"][k] for c in custos)
                   for k in (custos[0]["minutos"] if custos else ())}
        custo_3d = {"bases": round(sum(c["bases"] for c in custos), 2), "minutos": minutos}
        if minutos:
            txt = " / ".join("%s ~%d min" % (k.upper(), v) for k, v in minutos.items())
            mins = next(iter(minutos.values())) if len(minutos) == 1 else None
    pacientes = []
    for s in series[:8]:
        pacientes.append({
            "pid": str(s.get("pid") or ""),
            "uid8": str(s.get("uid") or "")[-8:],
            "cortes": _num(s.get("cortes")),
            "espessura_mm": s.get("espessura_mm"),
            "conjunto": _conjuntos_previstos(origem=origem, series=[s])[0]["nome"],
        })
    return {
        "versao": VERSAO_REVISAO,
        "origem": origem,
        "n_series": n,
        "series": pacientes,
        "mais": max(0, n - len(pacientes)),
        "tasks": list(tasks) + tarefas_neuro,
        "neuro_min": _nr.minutos(seg_neuro) if seg_neuro else None,
        "neuro_medido": neuro_medido,
        "destino": str(destino or ""),
        "device": str(device or ""),
        "suavizar_mm": suavizar_mm,
        "conjuntos": [] if so_neuro else _conjuntos_previstos(
            incluir_nv, incluir_cads, incluir_hnlnl, elegivel_tx,
            incluir_moose, origem, por_serie=estudos is not None,
            tasks=tasks, incluir_ts=incluir_ts, modos=estudos,
            series=series),
        "neuro": neuro,
        "so_neuro": so_neuro,
        "estudos": _estudos_da_fila(estudos),
        "achados_declarados": achados_declarados(series),
        "problemas": [{"uid8": str(p.get("uid8") or "")[-8:],
                       "o_que": ("motores" if p.get("o_que") == "motores"
                                 else "tasks"),
                       "erro": str(p.get("erro") or "")[:200]}
                      for p in problemas],
        "custo_3d": custo_3d,
        "prontas": prontas,
        "estimativa_min": mins,
        "estimativa": txt,
        "estacao": _estacao(device, n_series=n,
                            n_tasks=len(tasks)),
        "ocupado": ocupado or None,
        "aviso": FRASE_DA_FRONTEIRA,
        "onde": (u"Os arquivos são gravados AO LADO dos DICOM de cada série, "
                 u"na própria pasta do exame."),
    }


FRASE_DA_FRONTEIRA = (
    u"Tudo o que é gravado se mantém com sugestão não aprovada "
    u"(ApprovalStatus = UNAPPROVED). Revisar é ato médico — utilize as "
    u"ferramentas de Ver Segmentação e Reconstrução 3D para estudo. Não é um "
    u"dispositivo médico.")
ROTULO_DO_INICIAR = u"Começar a segmentar a fila agora"
ROTULO_DO_MAPA_3D = u"mapa de rótulos das Reconstruções 3D"
SEM_CONFERENCIA = (u"A conferência não pôde ser montada agora; a fila "
                   u"começa com o que está nela.")


def tag_da_fronteira(ident=u""):
    return (u'<p class="rc-fronteira"%s role="note"><span class="pt" '
            u'aria-hidden="true"></span><span data-radai-frase>%s</span></p>'
            % ((u' id="%s"' % ident) if ident else u"", FRASE_DA_FRONTEIRA))


CSS_DA_FRONTEIRA = u"""
.rc-fronteira{display:flex;align-items:flex-start;gap:9px;margin:14px 0 0;
 padding:10px 12px;border:1px solid var(--borda-aviso,#4a3a18);
 border-radius:var(--r-lg,8px);background:var(--fundo-aviso,#1c1608);
 color:var(--text,#e6edf7);font-size:12.5px;line-height:1.5;text-align:start}
.rc-fronteira .pt{width:7px;height:7px;border-radius:50%;flex:0 0 auto;
 margin-top:6px;background:var(--warn,#E1B23B)}
"""

CSS = u"""
<style id="radai-rev-css">
#radai_rev_fundo{position:fixed;inset:0;background:rgba(2,6,14,.72);
 z-index:9998;display:none}
#radai_rev{position:fixed;z-index:9999;left:50%;top:50%;
 transform:translate(-50%,-50%);width:min(760px,94vw);max-height:88vh;
 overflow:auto;display:none;background:var(--panel,#0b111a);
 border:1px solid var(--line-strong,#2a3a55);border-radius:12px;
 padding:20px 22px;box-shadow:0 24px 70px rgba(0,0,0,.6)}
#radai_rev h3{margin:0 0 4px;font-size:17px;color:var(--text,#e6edf7)}
#radai_rev .rev-sub{color:var(--text-muted,#8fa3bd);font-size:12.5px;
 margin:0 0 14px}
#radai_rev .rev-bl{border:1px solid var(--line,#1e293b);border-radius:9px;
 padding:11px 13px;margin:0 0 10px}
#radai_rev .rev-bl h4{margin:0 0 7px;font-size:11px;letter-spacing:.1em;
 text-transform:uppercase;color:var(--text-dim,#72829b);
 font-family:var(--mono,monospace)}
#radai_rev table{width:100%;border-collapse:collapse;font-size:12.5px}
#radai_rev td{padding:3px 0;vertical-align:top}
#radai_rev td.n{text-align:right;font-family:var(--mono,monospace);
 white-space:nowrap;color:var(--text-muted,#8fa3bd)}
#radai_rev .cj{display:flex;gap:7px;align-items:baseline;padding:2px 0}
#radai_rev .cj b{font-family:var(--mono,monospace);font-size:11px;
 min-width:52px;color:var(--text-dim,#72829b)}
#radai_rev .cj .nao{color:var(--text-dim,#72829b);text-decoration:line-through}
#radai_rev .pq{color:var(--text-dim,#72829b);font-size:11.5px}
#radai_rev .cj .ent{color:var(--accent,#4DA3FF);font-weight:600}
#radai_rev .rev-alerta{border-color:var(--aviso,#E1B23B);
 background:rgba(225,178,59,.08)}
#radai_rev .rev-clin{border-color:var(--accent,#4DA3FF);
 background:rgba(77,163,255,.08);font-size:12.5px;
 color:var(--text,#e6edf7)}
#radai_rev .rev-bt{display:flex;gap:9px;margin-top:16px;flex-wrap:wrap}
#radai_rev .rev-bt button{font:inherit;font-size:13px;padding:9px 18px;
 border-radius:7px;cursor:pointer;border:1px solid var(--line-strong,#2a3a55);
 background:var(--panel-2,#0f1729);color:var(--text,#e6edf7)}
#radai_rev .rev-bt button.pri{background:var(--ok,#12873F);
 border-color:var(--ok,#12873F);color:var(--ok-txt,#fff);font-weight:600}
#radai_rev .rev-bt button:focus-visible{outline:2px solid var(--accent,#4DA3FF);
 outline-offset:2px}
#radai_rev .rev-bt button:disabled{opacity:.45;cursor:not-allowed}
""" + CSS_DA_FRONTEIRA + u"""
</style>"""

HTML = u"""
<div id="radai_rev_fundo" onclick="radaiRevFechar()"></div>
<div id="radai_rev" role="dialog" aria-modal="true"
 aria-labelledby="radai_rev_tit">
 <h3 id="radai_rev_tit">Confira antes de come&ccedil;ar</h3>
 <p class="rev-sub" id="radai_rev_sub"></p>
 <div id="radai_rev_corpo"></div>
 <p id="radai_rev_termos_plugin" hidden></p>
 @FRONTEIRA@
 @MODO_DEDICADO@
 <div class="rev-bt">
  <button class="pri" id="radai_rev_ok" data-radai-frase>Começar a segmentar a fila agora</button>
  @BOTAO_DEDICADO@
  <button id="radai_rev_nao" onclick="if(!window.radaiDedicado?.voltar())radaiRevFechar()" data-radai-frase>Cancelar</button>
 </div>
</div>
<script>
var RADAI_REV_ACAO = null;
var RADAI_REV_VOLTA = null;
var RADAI_REV_SEM_CONFERENCIA = @SEM_CONFERENCIA@;

function radaiRevEsc(s){return String(s==null?'':s).replace(/&/g,'&amp;')
 .replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}

function radaiRevFechar(){
 if(window.radaiDedicado) window.radaiDedicado.fecharRevisao();
 var bt0 = document.getElementById('radai_rev_ok');
 if(bt0){
  if(typeof uiTexto === 'function') uiTexto(bt0, 'Começar a segmentar a fila agora');
  else bt0.textContent = 'Começar a segmentar a fila agora';
  bt0.disabled = false;
 }
 var d=document.getElementById('radai_rev');
 var f=document.getElementById('radai_rev_fundo');
 var aberto = d && d.style.display === 'block';
 if(d) d.style.display='none';
 if(f) f.style.display='none';
 RADAI_REV_ACAO = null;
 var volta = RADAI_REV_VOLTA; RADAI_REV_VOLTA = null;
 if(aberto && volta && volta.focus && document.contains(volta)){
  try{ volta.focus() }catch(e){}
 }
}

function radaiRevBloco(titulo, corpo, classe){
 return '<div class="rev-bl '+(classe||'')+'"><h4>'+radaiRevEsc(titulo)
  +'</h4>'+corpo+'</div>';
}

function radaiRevAbrir(d, aoIniciar, permitirDedicado){
 var corpo = document.getElementById('radai_rev_corpo');
 if(!corpo){ if(aoIniciar) aoIniciar(); return; }
 RADAI_REV_ACAO = aoIniciar;
 var termosPlugin=document.getElementById('radai_rev_termos_plugin');
 var emNeuro=!d && !permitirDedicado && (location.pathname==='/neuro'||location.pathname.startsWith('/neuro/'));
 termosPlugin.replaceChildren();
 termosPlugin.hidden=!emNeuro;
 if(emNeuro) termosPlugin.appendChild(window.uiLinkTermosDoPlugin('neuro-rt'));
 var _dlg = document.getElementById('radai_rev');
 if(!(_dlg && _dlg.style.display === 'block')) RADAI_REV_VOLTA = document.activeElement;
 // GUARDA: sem a conferencia (rota fora do ar), o dialogo abre so com a tag da regra 1 e o botao; nao vira portao.
 if(!d){
  var sub0 = document.getElementById('radai_rev_sub');
  if(typeof uiTexto === 'function') uiTexto(sub0, RADAI_REV_SEM_CONFERENCIA);
  else sub0.textContent = RADAI_REV_SEM_CONFERENCIA;
  corpo.innerHTML = '';
  var bt1 = document.getElementById('radai_rev_ok');
  if(typeof uiTexto === 'function') uiTexto(bt1, 'Começar a segmentar a fila agora');
  else bt1.textContent = 'Começar a segmentar a fila agora';
  bt1.disabled = false;
  try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
  document.getElementById('radai_rev_fundo').style.display='block';
  document.getElementById('radai_rev').style.display='block';
  if(window.radaiDedicado) window.radaiDedicado.revisar(!!permitirDedicado,false);
  if(bt1.disabled && permitirDedicado)document.getElementById('radai_rev_ded')?.focus();else bt1.focus();
  return;
 }

 var neuro = d.neuro || [];
 var sub = (d.origem === 'vigia')
  ? 'O Vigia vai começar a varrer a pasta e contornar sozinho o que achar.'
  : (d.so_neuro
     ? '%d pedido(s) do NEURO RT na fila. Nada começou ainda.'.replace('%d', neuro.length)
     : '%d série(s) selecionada(s). Nada começou ainda.'.replace('%d', d.n_series));
 var subEl = document.getElementById('radai_rev_sub');
 if(typeof uiTexto === 'function') uiTexto(subEl, sub); else subEl.textContent = sub;

 var h = '';

 var linhas = (d.series||[]).map(function(s){
  return '<tr><td>' + (s.pid ? radaiRevEsc(s.pid)
                      : '<span data-radai-frase>(sem ID)</span>')
   + ' <span class="pq">...' + radaiRevEsc(s.uid8) + '</span></td>'
   + '<td class="n">' + radaiRevEsc(s.cortes) + ' <span data-radai-frase>cortes</span>'
   + (s.espessura_mm ? (' &middot; ' + radaiRevEsc(s.espessura_mm) + ' mm') : '')
   + '</td><td class="n">' + radaiRevEsc(s.conjunto || '') + '</td></tr>';
 }).join('');
 if(d.mais) linhas += '<tr><td colspan="3" class="pq">'
  + 'e mais %s série(s)'.replace('%s', radaiRevEsc(d.mais)) + '</td></tr>';
 if(linhas) h += radaiRevBloco('o que vai ser processado',
  '<table>'+linhas+'</table>');

 var pedidos = neuro.map(function(p, i){
  return '<tr><td><span data-radai-frase>Pedido</span> ' + (i + 1) + '</td><td class="n">'
   + (p.modelos||[]).map(function(m){
      return '<span data-radai-frase>' + radaiRevEsc(m) + '</span>';
     }).join(' &middot; ') + (p.minutos ? '<br><span class="pq">' + 'cerca de %s min'.replace('%s', radaiRevEsc(p.minutos)) + '</span>' : '') + '</td></tr>';
 }).join('');
 if(pedidos) h += radaiRevBloco('pedidos do NEURO RT', '<table>' + pedidos + '</table>'
  + '<p class="pq" style="margin:7px 0 0" data-radai-frase>'
  + 'O RTSTRUCT de cada pedido é gravado ao lado da série de referência dele.</p>');

 var ests = (d.estudos||[]).map(function(m){
  return '<span style="margin-left:8px"><b>' + radaiRevEsc(m.n) + '</b> '
   + String(m.rotulo).split(', ').map(function(t){return '<span data-radai-frase>' + radaiRevEsc(t) + '</span>'}).join(', ') + '</span>';
 }).join('');
 if(d.origem !== 'vigia' && !d.so_neuro) h += radaiRevBloco('como vai rodar',
  '<table>'
  + (ests ? ('<tr><td>Estudos pedidos</td><td class="n">'
              + ests + '</td></tr>') : '')
  + '<tr><td>Modelos (tasks)</td><td class="n" data-radai-t="1" translate="no">'
  +   radaiRevEsc((d.tasks||[]).join(', ')) + '</td></tr>'
  + '<tr><td>Processamento</td><td class="n">'
  +   radaiRevEsc(d.device || 'auto') + '</td></tr>'
  + '<tr><td>Suavização</td><td class="n">'
  +   '%s mm (escala da tabela por estrutura)'.replace('%s', radaiRevEsc(d.suavizar_mm))
  +   '</td></tr>'
  + (d.prontas && d.prontas.diretas ? '<tr><td data-radai-frase>Saem direto do que já está pronto</td><td class="n">' + radaiRevEsc(d.prontas.diretas) + '</td></tr>' : '')
  + (d.prontas && d.prontas.aproveitam ? '<tr><td data-radai-frase>Aproveitam o que já está pronto</td><td class="n">' + radaiRevEsc(d.prontas.aproveitam) + '</td></tr>' : '')
  + (d.neuro_min ? '<tr><td>Tarefas do NEURO RT</td><td class="n">' + 'cerca de %s min'.replace('%s', radaiRevEsc(d.neuro_min))
     + (d.neuro_medido ? '' : '<br><span class="pq" data-radai-frase>Estimativa inicial. Depois da primeira vez, vale o tempo medido nesta estação.</span>') + '</td></tr>' : '')
  + '<tr><td>Tempo provável</td><td class="n">'
  +   radaiRevEsc(d.estimativa) + (d.custo_3d ? ' · ' + radaiRevEsc(d.custo_3d.bases) + ' <span data-radai-frase>bases equivalentes</span>' : '') + '</td></tr>'
  + '</table>'
  + '<p class="pq" style="margin:7px 0 0">'
  + 'A estimativa sai de dois pontos de medição. Numa máquina ocupada ela erra por um fator — serve para planejar a tarde, não para prometer hora.'
  + '</p>');

 var prob = (d.problemas||[]).map(function(p){
  return '<div class="rev-falha" style="padding:2px 0">! <span data-radai-frase>'
   + (p.o_que === 'motores'
      ? 'os motores de comparação desta série não foram calculados'
      : 'as tasks desta série não foram calculadas')
   + '</span> <span class="pq">...' + radaiRevEsc(p.uid8) + ' &middot; '
   + radaiRevEsc(p.erro) + '</span></div>';
 }).join('');
 if(prob) h += radaiRevBloco('o que ficou fora da conta', prob
  + '<p class="pq" style="margin:7px 0 0" data-radai-frase>'
  + 'O que falhou aqui não está na lista acima.</p>', 'rev-alerta');

 var achs = (d.achados_declarados||[]).map(function(a){
  return '<tr><td>' + radaiRevEsc(a.protocolo) + ' <span class="pq">...'
   + radaiRevEsc(a.uid8) + '</span></td><td class="n" data-radai-t="1" translate="no">'
   + radaiRevEsc((a.tasks||[]).join(', ')) + '</td></tr>';
 }).join('');
 if(achs) h += radaiRevBloco('detecção (ACHADO) declarada', '<table>' + achs + '</table>'
  + '<p class="pq" style="margin:7px 0 0" data-radai-frase>'
  + 'Confira os arquivos previstos abaixo. Os achados automáticos exigem revisão médica.</p>', 'rev-alerta');

 var cjs = (d.conjuntos||[]).map(function(c){
  return '<div class="cj"><b>' + radaiRevEsc(c.infixo || '\u2014') + '</b>'
   + '<span class="' + (c.sai ? (c.entregue ? 'ent' : '') : 'nao') + '">'
   + radaiRevEsc(c.nome) + '</span>'
   + (c.porque ? ('<span class="pq">' + radaiRevEsc(c.porque) + '</span>') : '')
   + '</div>';
 }).join('');
 if(!d.so_neuro) h += radaiRevBloco('arquivos que vão ser gravados', cjs
  + '<p class="pq" style="margin:7px 0 0">' + radaiRevEsc(d.onde) + '</p>');

 var est = d.estacao || {}, m = est.memoria || {}, avisos = [];
 if(!d.so_neuro && m.total_mb && m.livre_mb < 4000) avisos.push(
  'Memória livre baixa: %s MB. Segmentar uma TC de planejamento usa vários GB.'
  .replace('%s', m.livre_mb));
 (est.disco||[]).forEach(function(u){
  if(u.aperta) avisos.push(
   'Pouco espaço em %s: %s GB livres. A cópia de trabalho e o temporário do modelo precisam de disco.'
   .replace('%s', u.unidade).replace('%s', u.livre_gb));
 });
 (est.ganhos||[]).forEach(function(g){
  if(g.chave === 'gpu' && g.onde) avisos.push(g.detalhe + ' ' + g.onde + '.');
  if(g.chave === 'energia') avisos.push(g.rotulo + '. ' + g.detalhe);
 });
 if(avisos.length) h += radaiRevBloco('vale olhar antes',
  avisos.map(function(a){return '<div style="padding:2px 0">! <span data-radai-frase>'
   + radaiRevEsc(a) + '</span></div>'}).join(''), 'rev-alerta');


 var oc = d.ocupado, cede = oc && oc.quem === 'watcher';
 if(cede) h += '<div class="rev-bl"><p style="margin:0" data-radai-frase>A tarefa em curso do Vigia termina, e a sua série começa em seguida.</p></div>';
 if(oc && oc.quem && oc.quem !== 'lote' && !cede){
  h += '<div class="rev-bl rev-alerta"><h4>a máquina já está segmentando</h4>'
   + '<div><span data-radai-frase>O Vigia está processando:</span> <b>'
   + radaiRevEsc(oc.o_que) + '</b>'
   + (oc.etapa ? (' (' + radaiRevEsc(window.radaiFilaEtapa ? radaiFilaEtapa(oc.etapa) : oc.etapa) + ')') : '') + '</div>'
   + '<p style="margin:6px 0 0">'
   + 'Duas segmentações na mesma máquina estouram a memória. Pause o Vigia e espere a série atual terminar, ou use Configurações → Encerrar o programa → Fechar tudo para interromper agora.'
   + '</p></div>';
 }

 var bt = document.getElementById('radai_rev_ok');
 if(oc && oc.quem && oc.quem !== 'lote' && !cede){
  if(typeof uiTexto === 'function') uiTexto(bt, 'Não dá para começar agora');
  else bt.textContent = 'Não dá para começar agora';
  bt.disabled = true;
 } else {
  if(typeof uiTexto === 'function') uiTexto(bt, 'Começar a segmentar a fila agora');
  else bt.textContent = 'Começar a segmentar a fila agora';
  bt.disabled = false;
 }

 corpo.innerHTML = h;
 try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){}
 document.getElementById('radai_rev_fundo').style.display='block';
 document.getElementById('radai_rev').style.display='block';
 if(window.radaiDedicado) window.radaiDedicado.revisar(!!permitirDedicado,bt.disabled);
 if(bt.disabled && permitirDedicado)document.getElementById('radai_rev_ded')?.focus();else bt.focus();
}

document.addEventListener('click', function(ev){
 if(ev.target.closest?.('#radai_rev_ok')){
  if(window.radaiDedicado && window.radaiDedicado.confirmar()) return;
  var f = RADAI_REV_ACAO;
  radaiRevFechar();
  if(f) f();
 }
});
document.addEventListener('keydown', function(ev){
 var d = document.getElementById('radai_rev');
 if(!d || d.style.display !== 'block') return;
 if(ev.key === 'Escape'){ radaiRevFechar(); return }
 // GUARDA: aria-modal promete que o Tab nao sai do dialogo.
 if(ev.key === 'Tab'){
  if(typeof window.uiPrenderFoco === 'function'){ window.uiPrenderFoco(d, ev); return }
  var fs = Array.prototype.filter.call(d.querySelectorAll('button,[href],input,select,textarea,[tabindex]'),
   function(x){ return !x.disabled && x.getAttribute('tabindex') !== '-1' && x.offsetParent !== null });
  if(!fs.length){ ev.preventDefault(); return }
  var i = fs.indexOf(document.activeElement);
  if(ev.shiftKey){ if(i <= 0){ ev.preventDefault(); fs[fs.length-1].focus() } }
  else if(i < 0 || i === fs.length-1){ ev.preventDefault(); fs[0].focus() }
 }
});
</script>"""


def aplicar(pagina):
    if not pagina or u"radai-rev-css" in pagina:
        return pagina
    baixa = pagina.lower()
    fim_head = baixa.find(u"</head>")
    fim_corpo = baixa.rfind(u"</body>")
    if fim_head < 0 or fim_corpo < 0:
        return pagina
    try:
        from radai_dedicado_ui import BUTTON, CHOICE, CSS as CSS_DEDICADO, MONITOR
        import radai_config
        if (radai_config.chave_configurada("MODO_DEDICADO") or "1").lower() in ("0", "false", "off"):
            BUTTON = CHOICE = ""
    except ImportError:
        BUTTON = CHOICE = CSS_DEDICADO = MONITOR = ""
    estilos = CSS + CSS_DEDICADO
    saida = pagina[:fim_head] + estilos + pagina[fim_head:]
    corte = fim_corpo + len(estilos)
    import json
    html = (HTML.replace(u"@FRONTEIRA@", tag_da_fronteira(u"radai_rev_fronteira"))
            .replace(u"@SEM_CONFERENCIA@", json.dumps(SEM_CONFERENCIA, ensure_ascii=False)))
    return saida[:corte] + html.replace("@MODO_DEDICADO@", CHOICE).replace("@BOTAO_DEDICADO@", BUTTON) + MONITOR + saida[corte:]
