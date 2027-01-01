# -*- coding: utf-8 -*-
"""As peças de tela do Watcher: os campos da configuração, a pergunta da primeira abertura e a marca na fila."""

CAMPOS = ("WATCHER_AO_ABRIR", "WATCHER_DIAS", "WATCHER_BUSCA_MIN")
O_QUE_FAZ = (u"O Vigia procura exames novos na pasta favorita e deixa as estruturas prontas antes de você pedir.")
O_QUE_GRAVA = (u"Ele guarda arquivos na pasta do paciente, ao lado da série. "
               u"Nenhum RTSTRUCT é gravado sem você pedir.")
RODADAS = (u"estruturas do corpo", u"estruturas do AUTO", u"protocolos da região", u"achados e drenagens",
           u"estruturas que faltam")

CSS = u"""<style id="radai-watcher-css">
.wt-campos{display:grid;gap:12px;margin:12px 0 0;max-width:760px}
.wt-dois{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px 16px}
.wt-campos label.wt-rot{display:block;margin:0 0 6px;font-size:12px;line-height:1.4;font-weight:600;color:var(--text-muted)}
.wt-campos label.wt-liga{display:flex;align-items:center;gap:9px;margin:0;font-size:13px;font-weight:500;color:var(--text);cursor:pointer}
.wt-campos label.wt-liga input{width:17px;height:17px;margin:0;flex:none;accent-color:var(--accent)}
.wt-campos input[type=number],.wt-pasta input{box-sizing:border-box;margin:0;padding:8px 11px;border-radius:var(--r-md);
 border:1px solid var(--line-strong);background:var(--panel-2);color:var(--text);font:13px var(--font-mono,monospace)}
.wt-campos input[type=number]{width:96px}
.wt-campos input:focus-visible,.wt-pasta input:focus-visible,.wt-op:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.wt-ops{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 0;max-width:760px}
.wt-op{flex:1 1 220px;text-align:start;padding:11px 13px;border-radius:var(--r-md);border:1px solid var(--line-strong);
 background:var(--panel-2);color:var(--text);font:inherit;cursor:pointer;transition:border-color .15s ease,box-shadow .15s ease}
.wt-op b{display:block;font-size:13.5px}
.wt-op span{display:block;margin-top:2px;font-size:11.5px;line-height:1.45;color:var(--text-muted)}
.wt-op:hover{border-color:var(--accent-line)}
.wt-op[aria-checked="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.wt-noite{margin:16px 0 0;font-size:12.5px;font-weight:600;color:var(--text)}
.wt-dica{display:block;margin:5px 0 0;font-size:11px;color:var(--text-dim)}
.wt-pede{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 16px;align-items:start}
.wt-pede>img{width:76px;height:76px;border-radius:50%;object-fit:cover}
.wt-pede>.wt-corpo{min-width:0}
.wt-pede.sem-foto{grid-template-columns:minmax(0,1fr)}
.wt-pede p{margin:0 0 9px;font-size:13.5px;line-height:1.55;color:var(--text-muted)}
.wt-pede p:first-child{font-weight:600;color:var(--text)}
.wt-pasta{display:flex;flex-wrap:wrap;gap:8px}
.wt-pasta input{flex:1 1 220px;min-width:0}
.wt-pasta .ui-bt{margin:0}
.wt-msg{min-height:18px;margin:10px 0 0;font-size:12.5px;color:var(--text-muted)}
.wt-msg.ruim,.wt-pede p.ruim{color:var(--perigo)}
.wt-msg.ok{color:var(--success)}
.wt-acoes{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:10px;margin:12px 0 0}
.wt-acoes .ui-bt{margin:0}
.wt-marca{display:flex;align-items:center;gap:7px;padding:7px 10px;border-bottom:1px solid var(--line);
 font-size:11.5px;line-height:1.35;color:var(--text-muted)}
.wt-marca[hidden]{display:none}
.wt-marca a{flex:1 1 auto;min-width:0;color:inherit;text-decoration:none;overflow-wrap:anywhere}
.wt-marca a:hover{color:var(--text);text-decoration:underline}
.wt-pt{flex:none;width:8px;height:8px;border-radius:50%;background:var(--success)}
.pausado>.wt-pt,.wt-chip.pausado .wt-pt{background:var(--aviso)}
.wt-chip.parado .wt-pt{background:var(--text-dim)}
.radai-tarefas .wt-marca button{flex:none;margin:0;padding:5px 10px;min-height:28px;border-radius:var(--r-md);
 border:1px solid var(--line-strong);background:var(--panel-2);color:var(--text);font:600 11px/1.2 var(--font-display,inherit);cursor:pointer}
.radai-tarefas .wt-marca button:hover:not(:disabled){border-color:var(--accent)}
.radai-tarefas .wt-marca button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.radai-tarefas .cd.watcher{border-style:dotted;background:var(--panel)}
.radai-tarefas .cd.watcher.rodando{border-style:solid;border-color:var(--accent-line,var(--accent))}
.radai-tarefas .cd .tag.do-watcher{border-color:var(--accent-line,var(--accent));color:var(--accent)}
.wt-tit{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:0 0 6px;font-size:16px;font-weight:650;line-height:1.3;color:var(--text)}
.wt-chip{display:inline-flex;align-items:center;gap:7px;padding:2px 10px;border-radius:var(--r-pill);
 border:1px solid var(--line-strong);font-size:11.5px;font-weight:600;color:var(--text-muted)}
.wt-frase{margin:0 0 4px;max-width:78ch;font-size:13px;line-height:1.55;color:var(--text-muted)}
.wt-fatos{display:flex;flex-wrap:wrap;gap:6px 22px;margin:12px 0 0;font-size:12.5px;color:var(--text-muted)}
.wt-fatos b{font-weight:600;color:var(--text)}
.wt-fatos code{font-family:var(--font-mono);color:var(--text);overflow-wrap:anywhere}
.wt-agora{margin:12px 0 0;padding:10px 13px;border-radius:var(--r-md);border:1px solid var(--line);background:var(--panel-2);
 font-size:13px;line-height:1.5;color:var(--text);overflow-wrap:anywhere}
.wt-agora small{color:var(--text-muted);font-size:12px}
.wt-agora.aviso{border-color:var(--borda-aviso);background:var(--fundo-aviso);color:var(--aviso)}
.wt-rodadas{display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:8px;margin:14px 0 0;padding:0;list-style:none}
.wt-rodadas li{display:grid;gap:3px;align-content:start;padding:9px 11px;border-radius:var(--r-md);border:1px solid var(--line);background:var(--panel-2)}
.wt-rodadas li.agora{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.wt-rodadas b{font:600 19px/1.15 var(--font-mono);color:var(--text)}
.wt-rodadas span{font-size:11.5px;line-height:1.35;color:var(--text-muted)}
.wt-rodadas span::first-letter{text-transform:uppercase}
.wt-botoes{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0 0}
.wt-botoes .ui-bt{margin:0}
.wt-botoes [hidden]{display:none}
.wt-fatos button{margin:0;padding:0;border:0;background:none;color:var(--accent);font:inherit;text-decoration:underline;
 text-underline-offset:2px;cursor:pointer}
.wt-fatos button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.wt-guarda p{margin:0 0 12px;font-size:13px;line-height:1.55;color:var(--text-muted)}
.wt-guarda .wt-topo{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px;margin:0 0 10px}
.wt-guarda .wt-topo b{font-size:14px;color:var(--text)}
.wt-guarda .ui-bt{margin:0}
.wt-guarda ul{list-style:none;margin:0;padding:0;max-height:46vh;overflow:auto;border-top:1px solid var(--line)}
.wt-guarda li{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:2px 14px;align-items:center;padding:9px 2px;border-bottom:1px solid var(--line)}
.wt-guarda li b{display:block;font-size:13px;font-weight:600;color:var(--text);overflow-wrap:anywhere}
.wt-guarda li small{font-size:12px;color:var(--text-muted)}
.wt-guarda li .n{font:600 12.5px/1.3 var(--font-mono);color:var(--text);white-space:nowrap}
.wt-guarda .wt-certeza{margin:0 0 12px;padding:11px 13px;border-radius:var(--r-md);border:1px solid var(--borda-aviso);background:var(--fundo-aviso)}
.wt-guarda .wt-certeza p{color:var(--text)}
@media(max-width:520px){.wt-pede{grid-template-columns:minmax(0,1fr)}.wt-pede>img{width:56px;height:56px}}
</style>"""

JS = r"""<script id="radai-watcher-js">
(function(){
 if(window.radaiWatcher) return;
 function $(id){ return document.getElementById(id) }
 function fr(t){ return window.radaiFrase ? window.radaiFrase(t) : t }
 function retraduzir(){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 function por(el, t, classe){
  if(!el) return;
  if(classe !== undefined) el.className = classe;
  if(window.uiTexto) window.uiTexto(el, t); else el.textContent = t;
 }
 function pedir(rota, corpo){
  return fetch(rota, corpo === undefined ? {cache: 'no-store'}
   : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)})
  .then(function(r){ return r.json() });
 }
 var DA_RODADA = @RODADAS@;
 var DO_PASSO = {
  total: DA_RODADA[0], auto: DA_RODADA[1], ossos: 'corpos vertebrais, discos e costelas',
  cranio: 'protocolos do crânio',
  cabeca_pescoco_simples: 'protocolos da cabeça e pescoço', cabeca_pescoco: 'protocolos da cabeça e pescoço',
  torax: 'protocolos do tórax', sbrt_pulmao: 'protocolos do tórax', mama: 'protocolo da mama',
  abdome: 'protocolos do abdome', sbrt_figado: 'protocolos do abdome', abdome_rm: 'protocolos do abdome',
  pelve: 'protocolos da pelve', prostata: 'protocolos da pelve', prostata_pelve: 'protocolos da pelve',
  loja_prostatica: 'protocolos da pelve', pelve_ginecologica: 'protocolos da pelve', reto_pelve: 'protocolos da pelve',
  coluna: 'protocolo da coluna', coluna_rm: 'protocolo da coluna',
  mama_drenagens: 'drenagens', hnlnl: 'drenagens', lnl_pelvis_m: 'drenagens', lnl_pelvis_f: 'drenagens',
  lung_nodules: 'achados', liver_lesions: 'achados', liver_lesions_mr: 'achados', achados: 'achados',
  snc_rm: 'protocolos do crânio', neuro_nucleos_rm: 'protocolos do crânio', hipocampos_rm: 'protocolos do crânio',
  neuro_completa_rm: 'protocolos do crânio', quiasma_rm: 'protocolos do crânio',
  metastases_rm: 'achados', glioma_rm: 'achados', glioma_pos_rm: 'achados', meningioma_rm: 'achados',
  restante: DA_RODADA[4], estudo: 'Estudo Anatômico'
 };
 function passo(cod, rodada){ return DO_PASSO[cod] || DO_PASSO[String(cod || '').replace(/^achado_/, '')] || (/^achado_/.test(cod || '') ? 'achados' : '') || DA_RODADA[(rodada || 1) - 1] || DA_RODADA[0] }
 var RECUSA = {
  aprovacao: 'Falta a sua autorização para o Vigia guardar arquivos na pasta do paciente.',
  pasta: 'Escolha a pasta favorita: é nela que o Vigia procura os exames.',
  nuvem: 'A pasta favorita sincroniza com a nuvem, e o Vigia não guarda exame nela.',
  destino: 'O Vigia não pode guardar arquivos nesta pasta favorita. Escolha outra.',
  sem_espaco: 'Pouco espaço na pasta favorita. O Vigia volta quando houver espaço.',
  escrita: 'Esta estação não tem permissão para gravar na pasta favorita.',
  sem_escrita: 'Esta estação não tem permissão para gravar na pasta favorita.'
 };
 function recusa(cod){ return cod ? (RECUSA[cod] || 'O Vigia não conseguiu ligar.') : '' }
 var ERRO_DA_PASTA = {
  nao_existe: 'A pasta não existe ou não está acessível desta máquina.',
  sem_leitura: 'Sem permissão para ler esta pasta.',
  erro: 'Não consegui conferir a pasta.'
 };
 function erroDe(d){
  if(d && d.laudo && !(d.laudo.existe && d.laudo.leitura)) return ERRO_DA_PASTA[d.laudo.codigo] || 'Pasta recusada.';
  return (d && d.erro) || 'Não consegui gravar.';
 }
 function inteiro(el, menor, maior, padrao){
  var n = parseInt(el && el.value, 10);
  n = isNaN(n) ? padrao : Math.max(menor, Math.min(maior, n));
  if(el) el.value = String(n);
  return n;
 }
 function valores(p){
  var liga = $(p + 'WATCHER_AO_ABRIR'), v = {dias: inteiro($(p + 'WATCHER_DIAS'), 1, 60, 5),
                                             busca_min: inteiro($(p + 'WATCHER_BUSCA_MIN'), 1, 120, 5)};
  if(liga) v.ao_abrir = liga.checked;
  return v;
 }
 function preencher(p, c){
  var liga = $(p + 'WATCHER_AO_ABRIR');
  if(liga) liga.checked = c.ao_abrir !== false;
  if($(p + 'WATCHER_DIAS')) $(p + 'WATCHER_DIAS').value = String(c.dias || 5);
  if($(p + 'WATCHER_BUSCA_MIN')) $(p + 'WATCHER_BUSCA_MIN').value = String(c.busca_min || 5);
 }
 function hora(s){
  return new Date(s * 1000).toLocaleTimeString(document.documentElement.lang || navigator.language, {hour: '2-digit', minute: '2-digit'});
 }

 /* A marca na coluna da fila. */
 function marca(d){
  var cx = $('wt_marca'), w = d && d.watcher, bt = $('wt_fila_pausar'), pau = $('radai_pipe_pau');
  if(!cx) return;
  var turno = !!d && (d.cards || []).some(function(c){ return c.tipo === 'overnight' && c.estado === 'rodando' });
  cx.hidden = !(w && (w.ligado || turno));
  if(pau) por(pau, cx.hidden || (d.vez || {}).dono === 'vigia' ? 'Pausar fila' : 'Pausar pedidos');
  if(cx.hidden) return;
  cx.className = 'wt-marca' + (w.pausado ? ' pausado' : '');
  por($('wt_marca_tx'), w.pausado ? 'Fila automática pausada' : w.ligado ? 'Vigia ligado' : 'Ronda Automática ligada');
  por(bt, w.pausado ? 'Continuar a fila' : 'Pausar a fila');
  bt.setAttribute('data-pausar', w.pausado ? '0' : '1');
  bt.disabled = false;
 }
 function pausar(sim, bt){
  if(bt) bt.disabled = true;
  return pedir('/api/fila/pausar', {pausar: sim}).catch(function(){}).then(function(){
   if(bt) bt.disabled = false;
   if(window.radaiFilaCarregar) window.radaiFilaCarregar();
   if($('wt_tela')) atualizar();
  });
 }
 document.addEventListener('click', function(ev){
  var b = ev.target.closest && ev.target.closest('#wt_fila_pausar');
  if(b) pausar(b.getAttribute('data-pausar') === '1', b);
 });

 /* O cartão da série na fila. */
 function doCartao(c){
  var fim = {pronto: 1, sem_achado: 1, falhou: 1, nao_cabe: 1}, seguinte = (c.passos || []).filter(function(p){ return !fim[p.estado] })[0];
  var cod = c.passo || (seguinte || {}).cod;
  if(c.estado === 'pronto') return {rodada: '', frase: fr('Estruturas prontas para quando você pedir.')};
  if(c.estado === 'falhou') return {rodada: '', frase: ''};
  return {rodada: c.rodada ? fr('Rodada %s de 5').replace('%s', c.rodada) : '',
          frase: fr(c.estado === 'rodando' ? 'Preparando: %s' : 'A seguir: %s').replace('%s', fr(passo(cod, c.rodada)))};
 }

 /* A pergunta a quem já usava o app. */
 var aberta = false;
 function perguntar(cfg, aoFim){
  if(aberta || !window.uiModal) return;
  aberta = true;
  var no = document.createElement('div'), oculto = false, respondeu = false, md;
  try{ oculto = localStorage.getItem('suite.ajudante.oculto') === '1' }catch(e){}
  no.className = 'wt-pede' + (oculto ? ' sem-foto' : '');
  no.innerHTML = (oculto ? '' : '<img src="/api/roteiro/avatar/avatar" alt="">') + @PEDE@;
  $c('wtq_pasta').value = cfg.pasta || '';
  [['AO_ABRIR', cfg.ao_abrir], ['DIAS', cfg.dias], ['BUSCA_MIN', cfg.busca_min]].forEach(function(x){
   var e = $c('wtq_WATCHER_' + x[0]);
   if(e.type === 'checkbox') e.checked = x[1] !== false; else if(x[1]) e.value = String(x[1]);
  });
  function $c(id){ return no.querySelector('#' + id) }
  function nao(){
   if(respondeu) return; respondeu = true;
   pedir('/api/watcher/configurar', {aprovado: false}).catch(function(){}).then(function(){ if(aoFim) aoFim() });
  }
  $c('wtq_procurar').onclick = function(){
   if(window.uiExplorador) window.uiExplorador({titulo: 'Pasta favorita', origem: $c('wtq_procurar'), inicial: $c('wtq_pasta').value.trim(),
    aoUsar: function(p){ $c('wtq_pasta').value = p || ''; por($c('wtq_msg'), '', 'wt-msg') }});
  };
  $c('wtq_nao').onclick = function(){ md.fechar() };
  $c('wtq_sim').onclick = function(){
   var pasta = $c('wtq_pasta').value.trim(), sim = $c('wtq_sim');
   if(!pasta){ por($c('wtq_msg'), RECUSA.pasta, 'wt-msg ruim'); retraduzir(); $c('wtq_pasta').focus(); return }
   var v = valores('wtq_'); v.aprovado = true; v.pasta = pasta;
   sim.disabled = true;
   pedir('/api/watcher/configurar', v).then(function(d){
    if(!d || !d.ok) throw d;
    respondeu = true;
    return v.ao_abrir ? pedir('/api/watcher') : pedir('/api/watcher/ligar', {});
   }).then(function(d){
    var falta = d && !d.ligado ? (d.falta || d.recusa) : '';
    if(falta){ sim.disabled = false; por($c('wtq_msg'), recusa(falta), 'wt-msg ruim'); retraduzir(); respondeu = true; return }
    md.fechar();
    if(aoFim) aoFim();
    if(window.radaiFilaCarregar) window.radaiFilaCarregar();
   }).catch(function(d){ sim.disabled = false; por($c('wtq_msg'), erroDe(d), 'wt-msg ruim'); retraduzir() });
  };
  // GUARDA: o foco começa no campo da pasta; no botão de ligar, um Enter perdido daria a autorização sem ninguém ler.
  // GUARDA: fechar a pergunta pelo X, pelo Esc ou por fora conta como recusa; sem o sim nada é guardado na pasta do paciente.
  md = window.uiModal({titulo: 'Vigia', no: no, largura: 620, fecharFora: false, aoFechar: function(){ aberta = false; nao() }});
 }
 function coberta(){
  return document.hidden || document.readyState !== 'complete'
   || !!document.querySelector('dialog[open],.ui-modal-veu,.ui-pnl-veu.on,.ui-morfo')
   || /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || '');
 }
 function talvezPerguntar(){
  var rota = location.pathname.replace(/\/+$/, '') || '/';
  if(['/', '/suite', '/autocontorno', '/lote', '/vigia'].indexOf(rota) < 0) return;
  pedir('/api/watcher').then(function(d){
   if(!d || !d.ok || !d.perguntar) return;
   var calma = 0, t = setInterval(function(){
    calma = coberta() ? 0 : calma + 1;
    if(calma < 8) return;
    clearInterval(t);
    pedir('/api/watcher').then(function(x){ if(x && x.perguntar) perguntar(x.configuracao || {}, function(){ if($('wt_tela')) atualizar() }) });
   }, 400);
  }).catch(function(){});
 }

 /* O bloco do cartão 1 das Configurações. */
 function cartao(){
  if(!$('cfw_bloco')) return;
  var cfg = {}, LIGA = false;
  function pintarLiga(sim){
   LIGA = sim;
   document.querySelectorAll('.wt-op').forEach(function(b){
    var on = (b.getAttribute('data-liga') === '1') === sim;
    b.setAttribute('aria-checked', on ? 'true' : 'false'); b.tabIndex = on ? 0 : -1;
   });
  }
  function msg(t, tom){ por($('cfw_msg'), t || '', 'msg est-msg' + (tom ? ' ' + tom : '')); retraduzir() }
  function ler(){
   return pedir('/api/watcher').then(function(d){
    cfg = (d && d.configuracao) || {};
    preencher('cfw_', cfg); pintarLiga(cfg.aprovado === true && cfg.ao_abrir !== false);
    return d || {};
   });
  }
  function gravar(corpo){
   msg('');
   pedir('/api/watcher/configurar', corpo).then(function(d){
    if(!d || !d.ok) throw d;
    return ler().then(function(e){
     var falta = LIGA && !e.ligado ? recusa(e.recusa) : '';
     msg(falta || (LIGA ? 'Gravado. O Vigia liga ao abrir a Local Suite.' : 'Gravado. O Vigia fica desligado ao abrir.'), falta ? 'ruim' : 'ok');
    });
   }).catch(function(d){ ler().catch(function(){}); msg(erroDe(d), 'ruim') });
  }
  function escolher(sim){
   if(sim === LIGA && cfg.aprovado !== null && cfg.aprovado !== undefined) return;
   pintarLiga(sim);
   gravar(sim ? {aprovado: true, ao_abrir: true} : cfg.aprovado ? {ao_abrir: false} : {aprovado: false, ao_abrir: false});
  }
  document.querySelectorAll('.wt-op').forEach(function(b){
   b.addEventListener('click', function(){ escolher(b.getAttribute('data-liga') === '1') });
   b.addEventListener('keydown', function(e){
    if(['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].indexOf(e.key) < 0) return;
    e.preventDefault();
    var outro = document.querySelector('.wt-op[data-liga="' + (b.getAttribute('data-liga') === '1' ? '0' : '1') + '"]');
    outro.focus(); outro.click();
   });
  });
  ['WATCHER_DIAS', 'WATCHER_BUSCA_MIN'].forEach(function(k){
   $('cfw_' + k).addEventListener('change', function(){ gravar(valores('cfw_')) });
  });
  ler().catch(function(){});

  var mod = $('cfw_mod'), dias = $('cfw_noite_dias');
  function pintarMod(v){
   v = String(v || 'CT').toUpperCase().split(/[,;\s]+/).filter(Boolean).sort().join(',');
   mod.value = /^(CT|MR|CT,MR)$/.test(v) ? v : 'CT';
   var cx = mod.previousElementSibling; if(cx && cx._uiPintar) cx._uiPintar();
  }
  fetch('/api/config').then(function(r){ return r.json() }).then(function(d){
   var v = (d && d.valores) || {}, p = (d && d.padroes) || {};
   pintarMod(v.MODALITIES || p.MODALITIES);
   dias.value = String(Math.max(0, parseInt(v.DAYS_BACK || p.DAYS_BACK || '0', 10) || 0));
  }).catch(function(){});
  function noite(){
   var m = $('cfw_noite_msg');
   pedir('/api/config', {valores: {MODALITIES: mod.value, DAYS_BACK: String(inteiro(dias, 0, 3650, 0))}}).then(function(d){
    if(!d || !d.ok) throw d;
    return (d.salvos || []).length ? pedir('/api/reiniciar', {}).then(function(){ return true }) : false;
   }).then(function(){ por(m, 'Gravado. Vale no próximo turno.', 'msg est-msg ok'); retraduzir() })
    .catch(function(d){ por(m, erroDe(d), 'msg est-msg ruim'); retraduzir() });
  }
  mod.addEventListener('change', noite); dias.addEventListener('change', noite);
 }

 /* A parte de cima da tela Watcher & Overnight Run. */
 var lendo = null;
 function pintarTela(d){
  var c = d.configuracao || {}, falta = !d.ligado ? recusa(d.recusa || (c.aprovado ? '' : 'aprovacao')) : recusa(d.recusa);
  var chip = $('wt_chip');
  chip.className = 'wt-chip' + (!d.ligado ? ' parado' : d.pausado ? ' pausado' : '');
  por($('wt_chip_tx'), !d.ligado ? 'Parado' : d.pausado ? 'Pausado' : 'Ligado');
  por($('wt_pasta'), c.pasta || ''); $('wt_pasta').hidden = !c.pasta; $('wt_sem_pasta').hidden = !!c.pasta;
  $('wt_periodo').textContent = fr('últimos %s dias').replace('%s', c.dias || 5);
  $('wt_busca').textContent = d.ultima_busca ? hora(d.ultima_busca) : '';
  $('wt_busca').hidden = !d.ultima_busca; $('wt_sem_busca').hidden = !!d.ultima_busca;
  pintarOcupado(d.ocupado);
  var conta = (d.ligado && d.contagem) || [0, 0, 0, 0, 0, 0];
  document.querySelectorAll('#wt_rodadas li').forEach(function(li, i){
   li.querySelector('b').textContent = String(conta[i]);
   li.classList.toggle('agora', !!d.ligado && !!d.atual && i === (d.rodada || 1) - 1);
  });
  var ag = $('wt_agora'), a = d.atual;
  ag.className = 'wt-agora' + (falta ? ' aviso' : '');
  if(falta) por(ag, falta);
  else if(a){
   por(ag, '');
   ag.textContent = fr('Preparando: %s').replace('%s', fr(passo(a.passo, d.rodada)));
   var s = document.createElement('small');
   s.textContent = ' · ' + [a.rotulo, a.desde ? fr('desde %s').replace('%s', hora(a.desde)) : ''].filter(Boolean).join(' · ');
   ag.appendChild(s);
  } else por(ag, d.pausado ? 'Pausado. O que você pediu à mão continua.'
    : d.ligado ? 'Nenhum exame para preparar agora. Ele procura de novo sozinho.' : 'O Vigia está parado.');
  $('wt_ligar').hidden = !!d.ligado; $('wt_desligar').hidden = !d.ligado; $('wt_procurar').hidden = !d.ligado || !!d.pausado;
  $('wt_pausar').hidden = !d.ligado;
  por($('wt_pausar'), d.pausado ? 'Continuar o Vigia' : 'Pausar o Vigia');
  $('wt_pausar').setAttribute('data-pausar', d.pausado ? '0' : '1');
  retraduzir();
 }
 function lingua(){ return document.documentElement.lang || navigator.language }
 function peso(b){
  var m = (b || 0) / 1048576, u = m >= 1024 ? ' GB' : ' MB';
  if(m >= 1024) m /= 1024;
  return Number(m).toLocaleString(lingua(), {maximumFractionDigits: m >= 100 ? 0 : 1}) + u;
 }
 function pintarOcupado(o){
  if(!$('wt_ocupa') || !o) return;
  $('wt_ocupa_cx').hidden = !o.series;
  $('wt_ocupa').textContent = fr('%s, exames: %s').replace('%s', peso(o.bytes)).replace('%s', Number(o.series).toLocaleString(lingua()));
 }
 function dia(d){
  d = String(d || '');
  return /^\d{8}$/.test(d) ? new Date(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6)).toLocaleDateString(lingua()) : '';
 }

 /* O que está guardado ao lado de cada série, com o botão de limpar. */
 function guardado(origem){
  var no = document.createElement('div'), md;
  no.className = 'wt-guarda';
  no.innerHTML = '<p data-radai-frase>Fica ao lado de cada série, sem prazo. Limpar tira os mapas e as cópias de RTSTRUCT que o Vigia guardou. As estruturas e as suas correções ficam.</p>'
   + '<div class="wt-certeza" hidden><p data-radai-frase>Sem os mapas, o próximo pedido roda tudo outra vez, e o Vigia não prepara de novo sozinho o que você limpar.</p>'
   + '<button type="button" class="ui-bt perigo sim"></button> <button type="button" class="ui-bt nao" data-radai-frase>Cancelar</button></div>'
   + '<div class="wt-topo"><b data-radai-t="1"></b><button type="button" class="ui-bt tudo" data-radai-frase>Limpar todos</button></div>'
   + '<p class="wt-msg" role="status"></p><ul></ul>';
  function q(s){ return no.querySelector(s) }
  function perguntarAntes(uids, voltar){
   q('.wt-certeza').hidden = false;
   por(q('.sim'), uids.length > 1 ? 'Limpar todos' : 'Limpar este exame');
   q('.sim').disabled = false;
   q('.sim').onclick = function(){
    q('.sim').disabled = true;
    pedir('/api/watcher/limpar', {series: uids}).then(function(d){
     if(!d || !d.ok) throw d;
     q('.wt-certeza').hidden = true;
     pintar(d);
     q('.wt-msg').textContent = [fr('Espaço livre a mais: %s.').replace('%s', peso(d.livrou)),
      d.em_uso ? fr('Um exame está em uso agora e ficou como estava.') : ''].filter(Boolean).join(' ');
    }).catch(function(){ q('.sim').disabled = false; por(q('.wt-msg'), 'Não consegui limpar. Tente de novo.', 'wt-msg ruim') });
   };
   q('.nao').onclick = function(){ q('.wt-certeza').hidden = true; voltar.focus() };
   retraduzir(); q('.nao').focus();
  }
  function pintar(d){
   var L = d.series || [], ul = q('ul');
   pintarOcupado(d.ocupado);
   q('.wt-topo b').textContent = L.length ? peso(d.ocupado.bytes) : '';
   q('.tudo').hidden = !L.some(function(s){ return s.bytes_limpar > 4096 });
   q('.tudo').onclick = function(){ perguntarAntes(L.map(function(s){ return s.uid }), this) };
   ul.textContent = '';
   if(!L.length) por(q('.wt-msg'), 'Nada guardado ainda.', 'wt-msg');
   L.forEach(function(s){
    var li = document.createElement('li'), a = document.createElement('div'), n = document.createElement('span'), b = document.createElement('button');
    var t = document.createElement('b'), m = document.createElement('small');
    t.textContent = [s.pid, s.modalidade === 'MR' ? fr('RM') : fr('TC'), dia(s.date)].filter(Boolean).join(' · ');
    m.textContent = [s.estruturas ? fr('%s estruturas').replace('%s', Number(s.estruturas).toLocaleString(lingua())) : '',
     s.cortes ? fr('%s cortes').replace('%s', Number(s.cortes).toLocaleString(lingua())) : '',
     s.editadas ? fr('Editadas à mão: %s').replace('%s', Number(s.editadas).toLocaleString(lingua())) : ''].filter(Boolean).join(' · ');
    a.appendChild(t); a.appendChild(m);
    n.className = 'n'; n.textContent = peso(s.bytes);
    b.type = 'button'; b.className = 'ui-bt'; b.disabled = !(s.bytes_limpar > 4096);
    por(b, b.disabled ? 'Já limpo' : 'Limpar');
    b.onclick = function(){ perguntarAntes([s.uid], b) };
    li.appendChild(a); li.appendChild(n); li.appendChild(b); ul.appendChild(li);
   });
   retraduzir();
  }
  md = window.uiModal({titulo: 'Guardado pelo Vigia', no: no, largura: 720, origem: origem});
  por(q('.wt-msg'), 'carregando…', 'wt-msg');
  pedir('/api/watcher/guardadas').then(function(d){ por(q('.wt-msg'), '', 'wt-msg'); pintar(d) })
   .catch(function(){ por(q('.wt-msg'), 'Não consegui ler o que está guardado.', 'wt-msg ruim'); retraduzir() });
  return md;
 }
 function atualizar(){
  if(document.hidden || lendo) return;
  lendo = pedir('/api/watcher').then(function(d){ if(d && d.ok) pintarTela(d) }).catch(function(){}).then(function(){ lendo = null });
 }
 function mandar(rota, b){
  b.disabled = true;
  pedir(rota, {}).then(function(d){
   if(d && d.falta === 'aprovacao') return perguntar(d.configuracao || {}, atualizar);
   if(d && d.ok !== undefined && d.configuracao) pintarTela(d.falta ? Object.assign({}, d, {recusa: d.falta}) : d); else atualizar();
   if(window.radaiFilaCarregar) window.radaiFilaCarregar();
  }).catch(function(){}).then(function(){ b.disabled = false });
 }
 function tela(){
  if(!$('wt_tela')) return;
  $('wt_ligar').onclick = function(){ mandar('/api/watcher/ligar', this) };
  $('wt_desligar').onclick = function(){ mandar('/api/watcher/desligar', this) };
  $('wt_procurar').onclick = function(){ mandar('/api/watcher/procurar', this) };
  $('wt_guardado').onclick = function(){ guardado(this) };
  $('wt_pausar').onclick = function(){ pausar(this.getAttribute('data-pausar') === '1', this) };
  atualizar(); setInterval(atualizar, 5000);
  document.addEventListener('visibilitychange', atualizar);
  document.addEventListener('radai-estado-mudou', atualizar);
 }
 window.radaiWatcher = {passo: passo, recusa: recusa, valores: valores, preencher: preencher, marca: marca, doCartao: doCartao, perguntar: perguntar};
 function iniciar(){ cartao(); tela(); talvezPerguntar(); if(window.RADAI_FILA_D) marca(window.RADAI_FILA_D) }
 if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar, {once: true}); else iniciar();
})();
</script>"""


def _numeros(prefixo):
    return (u'<div class="wt-dois">'
            u'<div><label class="wt-rot" for="{p}WATCHER_DIAS" data-radai-frase>Período dos exames, em dias</label>'
            u'<input type="number" id="{p}WATCHER_DIAS" min="1" max="60" step="1" value="5" inputmode="numeric"></div>'
            u'<div><label class="wt-rot" for="{p}WATCHER_BUSCA_MIN" data-radai-frase>Intervalo entre as buscas, em minutos</label>'
            u'<input type="number" id="{p}WATCHER_BUSCA_MIN" min="1" max="120" step="1" value="5" inputmode="numeric"></div>'
            u'</div>').format(p=prefixo)


def campos_html(prefixo=u"f_"):
    """Os três campos, os mesmos no primeiro uso e na pergunta do ajudante. No cartão 1, o de ligar vira duas opções."""
    return (u'<div class="wt-campos"><label class="wt-liga"><input type="checkbox" id="%sWATCHER_AO_ABRIR" checked>'
            u'<span data-radai-frase>Ligar o Vigia ao abrir a Local Suite</span></label>%s</div>' % (prefixo, _numeros(prefixo)))


def _pergunta_html():
    return (u'<div class="wt-corpo"><p data-radai-frase>Posso deixar as estruturas prontas antes de você pedir?</p>'
            u'<p data-radai-frase>%s</p><p data-radai-frase>%s</p>'
            u'<div class="wt-campos"><div><label class="wt-rot" for="wtq_pasta" data-radai-frase>Pasta favorita, onde chegam as TCs de simulação</label>'
            u'<div class="wt-pasta"><input type="text" id="wtq_pasta" autofocus spellcheck="false" autocomplete="off">'
            u'<button type="button" class="ui-bt" id="wtq_procurar" data-radai-frase>Procurar…</button></div></div></div>%s'
            u'<p class="wt-msg" id="wtq_msg" role="status"></p>'
            u'<div class="wt-acoes"><button type="button" class="ui-bt op" id="wtq_nao" data-radai-frase>Agora não</button>'
            u'<button type="button" class="ui-bt pri" id="wtq_sim" data-radai-frase>Ligar o Vigia</button></div></div>'
            % (O_QUE_FAZ, O_QUE_GRAVA, campos_html(u"wtq_")))


def cartao_html():
    """O bloco Watcher & Overnight Run do cartão 1 das Configurações."""
    return (u'<div class="est-bloco" id="cfw_bloco">'
            u'<div class="est-rot" id="cfw_rot"><span data-radai-frase>Vigia &amp; Ronda Automática</span></div>'
            u'<p class="est-frase"><span data-radai-frase>%s</span> <span data-radai-frase>%s</span></p>'
            u'<div class="wt-ops" role="radiogroup" aria-labelledby="cfw_rot">'
            u'<button class="wt-op" type="button" role="radio" data-liga="1" aria-checked="false" tabindex="-1">'
            u'<b data-radai-frase>Ligar o Vigia ao abrir a Local Suite</b><span data-radai-frase>Ele trabalha sozinho e cede a vez ao que você pedir</span></button>'
            u'<button class="wt-op" type="button" role="radio" data-liga="0" aria-checked="false" tabindex="0">'
            u'<b data-radai-frase>Não ligar sozinho</b><span data-radai-frase>Você liga quando quiser, na tela Vigia &amp; Ronda Automática</span></button></div>'
            u'<div class="wt-campos">%s</div><p class="msg est-msg" id="cfw_msg" aria-live="polite"></p>'
            u'<p class="wt-noite" data-radai-frase>O que a Ronda Automática já traz preenchido</p>'
            u'<div class="wt-campos"><div class="wt-dois"><div><label class="wt-rot" for="cfw_mod" data-radai-frase>Modalidades</label>'
            u'<select id="cfw_mod" data-ui-seg aria-label="Modalidades"><option value="CT">TC</option><option value="MR">RM</option>'
            u'<option value="CT,MR">TC e RM</option></select></div>'
            u'<div><label class="wt-rot" for="cfw_noite_dias" data-radai-frase>Dias para trás</label>'
            u'<input type="number" id="cfw_noite_dias" min="0" max="3650" step="1" value="0" inputmode="numeric">'
            u'<span class="wt-dica" data-radai-frase>0 = todo o histórico, pela data da série</span></div></div></div>'
            u'<p class="msg est-msg" id="cfw_noite_msg" aria-live="polite"></p></div>'
            % (O_QUE_FAZ, O_QUE_GRAVA, _numeros(u"cfw_")))


def primeiro_uso_html():
    """A seção do Watcher na primeira configuração, logo depois da pasta favorita."""
    return (u'<section class="pu-cx" aria-labelledby="pu_tw" id="pu_cx_watcher">'
            u'<h2><span id="pu_tw" data-radai-frase>Vigia</span></h2>'
            u'<p data-radai-frase>%s</p><p data-radai-frase>%s</p>%s</section>'
            % (O_QUE_FAZ, O_QUE_GRAVA, campos_html(u"pu_")))


def tela_html():
    """A parte de cima da tela Watcher & Overnight Run."""
    rodadas = u"".join(u'<li><b>0</b><span data-radai-frase>%s</span></li>' % r for r in RODADAS)
    return (u'<section class="ov-controle" id="wt_tela" aria-labelledby="wt_h">'
            u'<h2 class="wt-tit"><span id="wt_h" data-radai-frase>Vigia</span><span class="wt-chip parado" id="wt_chip" role="status">'
            u'<span class="wt-pt" aria-hidden="true"></span><span id="wt_chip_tx" data-radai-frase>Parado</span></span></h2>'
            u'<p class="wt-frase"><span data-radai-frase>%s</span> <span data-radai-frase>%s</span></p>'
            u'<div class="wt-fatos"><span><span data-radai-frase>Pasta favorita</span>: <code id="wt_pasta" data-radai-t="1" translate="no" hidden></code>'
            u'<b id="wt_sem_pasta" data-radai-frase>Nenhuma pasta selecionada</b></span>'
            u'<span><span data-radai-frase>Exames</span>: <b id="wt_periodo" data-radai-t="1"></b></span>'
            u'<span><span data-radai-frase>Última busca</span>: <b id="wt_busca" data-radai-t="1" hidden></b>'
            u'<b id="wt_sem_busca" data-radai-frase>ainda não procurou</b></span>'
            u'<span id="wt_ocupa_cx" hidden><span data-radai-frase>Ocupa ao lado dos exames</span>: <b id="wt_ocupa" data-radai-t="1"></b> '
            u'<button type="button" id="wt_guardado" data-radai-frase>Ver e limpar</button></span></div>'
            u'<div class="wt-agora" id="wt_agora" role="status" data-radai-frase>O Vigia está parado.</div>'
            u'<ol class="wt-rodadas" id="wt_rodadas" aria-label="Exames em cada rodada">%s'
            u'<li><b>0</b><span data-radai-frase>prontos</span></li></ol>'
            u'<div class="wt-botoes"><button type="button" class="ui-bt pri" id="wt_ligar" data-radai-frase>Ligar o Vigia</button>'
            u'<button type="button" class="ui-bt" id="wt_pausar" hidden data-radai-frase>Pausar o Vigia</button>'
            u'<button type="button" class="ui-bt" id="wt_procurar" hidden data-radai-frase>Procurar exames agora</button>'
            u'<button type="button" class="ui-bt" id="wt_desligar" hidden data-radai-frase>Desligar o Vigia</button>'
            u'<a class="ui-bt op" href="/config#ps_geral" data-radai-frase>Abrir Configurações</a></div></section>'
            % (O_QUE_FAZ, O_QUE_GRAVA, rodadas))


def marca_da_fila_html():
    """A marca do Watcher ligado e o botão de pausar e continuar a fila, na coluna da direita."""
    return (u'<div class="wt-marca" id="wt_marca" hidden><span class="wt-pt" aria-hidden="true"></span>'
            u'<a href="/vigia" id="wt_marca_tx" role="status" data-radai-frase>Vigia ligado</a>'
            u'<button type="button" id="wt_fila_pausar" data-pausar="1" data-radai-frase '
            u'title="Vale para o Vigia e a Ronda Automática, depois da tarefa em curso. O que você pediu à mão continua.">Pausar a fila</button></div>')


def script():
    import json
    # GUARDA: a barra invertida impede que um "</" dentro do texto feche o <script>.
    return (JS.replace("@RODADAS@", json.dumps(RODADAS, ensure_ascii=False))
            .replace("@PEDE@", json.dumps(_pergunta_html(), ensure_ascii=False).replace("</", "<\\/")))


def aplicar(pagina):
    """Põe a folha e o script na página, uma vez só."""
    if not pagina or u"radai-watcher-js" in pagina:
        return pagina
    cabeca, corpo = pagina.lower().find(u"</head>"), pagina.lower().rfind(u"</body>")
    if cabeca < 0 or corpo < 0:
        return pagina
    return pagina[:cabeca] + CSS + pagina[cabeca:corpo] + script() + pagina[corpo:]
