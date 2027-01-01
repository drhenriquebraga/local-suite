# -*- coding: utf-8 -*-
import radai_config

ROTA = "/primeiro-uso"
ROTA_API = "/api/primeiro-uso"
PORTAS = ("/", "/suite")
INICIAR = frozenset(("/api/vigia/ligar", "/api/overnight/iniciar", "/api/pipeline/iniciar",
                      "/api/lote/enfileirar", "/api/lote/refazer_pos", "/api/lote/iniciar",
                      "/api/forge/abrir"))
ERRO_NOME = u"Informe seu nome ou o da clínica para continuar."


def _favorita(valores):
    return radai_config.pasta_favorita_configurada(valores)


def _watcher(valores):
    """O que a estação guarda do Watcher, com o padrão no lugar do que falta."""
    def inteiro(chave, padrao):
        menor, maior = radai_config.FAIXA_DO_WATCHER[chave]
        try:
            return min(maior, max(menor, int(str(valores.get(chave) or "").split("#")[0].strip())))
        except ValueError:
            return padrao
    aprovado = str(valores.get("WATCHER_APROVADO") or "").split("#")[0].strip()
    return {"aprovado": {"1": True, "0": False}.get(aprovado), "ao_abrir": inteiro("WATCHER_AO_ABRIR", 1) == 1,
            "dias": inteiro("WATCHER_DIAS", 5), "busca_min": inteiro("WATCHER_BUSCA_MIN", 5)}


def _mudancas_do_watcher(pedido, valores):
    """As chaves do Watcher que o pedido muda. Desmarcado na primeira configuração vale como recusa."""
    atual = _watcher(valores)
    liga = pedido.get("ligar") is True
    quero = {"WATCHER_APROVADO": "1" if liga else "0", "WATCHER_AO_ABRIR": "1" if liga else "0"}
    for chave, nome in (("WATCHER_DIAS", "dias"), ("WATCHER_BUSCA_MIN", "busca_min")):
        quero[chave] = str(_watcher({chave: pedido.get(nome)})[nome])
    tenho = {"WATCHER_APROVADO": {True: "1", False: "0"}.get(atual["aprovado"], ""), "WATCHER_AO_ABRIR": str(int(atual["ao_abrir"])),
             "WATCHER_DIAS": str(atual["dias"]), "WATCHER_BUSCA_MIN": str(atual["busca_min"])}
    return {k: v for k, v in quero.items() if tenho[k] != v}


def estado(caminho):
    _t, valores = radai_config.ler_arquivo(caminho)
    tps = radai_config.tps_canonico(valores.get("TPS_DESTINO", u""))
    envio = radai_config.envio_externo(caminho)
    # GUARDA: estação atualizada sem a resposta das conexões externas volta ao primeiro uso para responder.
    rebuild = radai_config.identificacao_local(valores)
    return {"feito": bool(tps) and envio is not None and bool(rebuild["clinica"]), "tps": tps, "pasta": _favorita(valores),
            "envio": envio, "rebuild": rebuild, "watcher": _watcher(valores),
            "rotulo": radai_config.rotulo_do_tps(tps),
            "tps_validos": list(radai_config.TPS_VALIDOS)}


def linha_do_registro(r):
    mudou = r.get("mudou") or ()
    partes = []
    if radai_config.CHAVE_ENVIO_EXTERNO in mudou:
        partes.append(u"conexoes externas %s" % (u"permitidas" if r.get("envio") else u"desligadas"))
    if "TPS_DESTINO" in mudou:
        partes.append(u"TPS_DESTINO=%s (%s, o padrao; o anel se ajusta em "
                      u"Configuracoes > Geral)"
                      % (r["tps"], radai_config.rotulo_do_tps(r["tps"])))
    if "PASTA_FAVORITA" in mudou:
        partes.append(u"pasta favorita gravada" if r.get("pasta")
                      else u"pasta favorita apagada")
    if "IN_HOUSE_REBUILD" in mudou:
        partes.append(u"identificação da instalação atualizada")
    if any(k.startswith("WATCHER_") for k in mudou):
        partes.append(u"configuração do Vigia gravada")
    if not partes:
        partes.append(u"pulado, sem mudanca" if r.get("pulou")
                      else u"sem mudanca")
    return u"primeiro uso: " + u", ".join(partes)


ANCORA_DO_CANTO = u'<div class="ac-lang"><span data-radai-idiomas></span></div>'

CANTO = (u'<div class="ac-lang"><span data-radai-idiomas></span>'
         u'<select data-ui-seg data-ui-tema aria-label="Aparência">'
         u'<option value="claro" data-ui-icone="sol" title="Modo claro">Claro</option>'
         u'<option value="escuro" data-ui-icone="lua" title="Modo escuro">Escuro</option>'
         u'<option value="sistema" data-ui-icone="monitor" '
         u'title="Seguir o tema do sistema">Sistema</option>'
         u'</select></div>')


def com_canto(pagina):
    return pagina.replace(ANCORA_DO_CANTO, CANTO, 1)


def gravar_envio(caminho, permitir, modelo=u""):
    valor = "1" if permitir is True else "0"
    ok, erro = radai_config.escrever(caminho, {radai_config.CHAVE_ENVIO_EXTERNO: valor}, modelo=modelo)
    if not ok:
        return False, {"ok": False, "erro": erro}
    return True, {"ok": True, "envio": valor == "1", "mudou": [radai_config.CHAVE_ENVIO_EXTERNO]}


def gravar(caminho, pasta=None, modelo=u"", validar=None, pular=False, rebuild=None, watcher=None):
    validar = validar or radai_config.validar_favorita
    _t, valores = radai_config.ler_arquivo(caminho)
    mudancas = {}
    anterior = radai_config.identificacao_local(valores)["clinica"]
    if pular or rebuild is None:
        if not anterior:
            return False, {"ok": False, "erro": ERRO_NOME}
    else:
        if not isinstance(rebuild, dict) or rebuild.get("ativo") is not True:
            return False, {"ok": False, "erro": ERRO_NOME}
        try:
            nome = radai_config.nome_da_clinica(rebuild.get("clinica", ""))
        except ValueError:
            nome = ""
        if not nome:
            return False, {"ok": False, "erro": ERRO_NOME}
        if nome != anterior:
            mudancas.update(IN_HOUSE_REBUILD="1", CLINICA_REBUILD=nome)
    if radai_config.envio_externo(caminho) is None:
        mudancas[radai_config.CHAVE_ENVIO_EXTERNO] = "0"
    tps = radai_config.tps_canonico(valores.get("TPS_DESTINO", u""))
    if not tps:
        tps = radai_config.TPS_PADRAO
        mudancas["TPS_DESTINO"] = tps
    editar_pasta = pasta is not None and not pular
    pasta = u"%s" % (pasta or u"")
    pasta = pasta.strip().strip('"')
    atual = _favorita(valores)
    laudo = None
    if editar_pasta and pasta != atual:
        if pasta:
            laudo = validar(pasta)
            if not (laudo.get("existe") and laudo.get("leitura")):
                return False, {"ok": False, "laudo": laudo,
                               "erro": u"pasta recusada"}
            mudancas["PASTA_FAVORITA"] = pasta
        elif atual:
            mudancas["PASTA_FAVORITA"] = u""
    if isinstance(watcher, dict) and not pular:
        mudancas.update(_mudancas_do_watcher(watcher, valores))
    if mudancas:
        ok, erro = radai_config.escrever(caminho, mudancas, modelo=modelo)
        if not ok:
            return False, {"ok": False, "erro": erro}
    final = pasta if "PASTA_FAVORITA" in mudancas else atual
    depois = _watcher(dict(valores, **mudancas))
    return True, {"ok": True, "tps": tps, "pasta": final, "watcher": depois["aprovado"] is True and depois["ao_abrir"], "pulou": bool(pular),
                  "mudou": sorted(mudancas), "laudo": laudo,
                  "envio": radai_config.envio_externo(caminho) is True}


CSS = u"""
#rebuild .pu-linha{align-items:center}
#rebuild label{font-size:13px;font-weight:600}
#rebuild #pu_clinica{font-family:inherit}
#rebuild #pu_previa{overflow-wrap:anywhere;color:var(--accent,#4da3ff)}
#pu_pular[hidden]{display:none}
.pu-passos{display:flex;flex-wrap:wrap;gap:8px 18px;margin:22px 0 0;padding:0;
 list-style:none;font-size:12px;color:var(--text-dim,#72829b)}
.pu-passos li{display:flex;align-items:center;gap:7px}
.pu-passos .n{display:inline-flex;align-items:center;justify-content:center;
 width:20px;height:20px;border-radius:50%;border:1px solid var(--line-strong,#2a3a55);
 font:600 11px/1 var(--font-mono,monospace)}
.pu-passos .feito .n{background:var(--success,#5BC57F);border-color:var(--success,#5BC57F);
 color:var(--bg-0,#060d1a)}
.pu-passos .agora{color:var(--text,#e6edf7)}
.pu-passos .agora .n{border-color:var(--accent,#4DA3FF);color:var(--accent,#4DA3FF)}
.pu-cx{margin:22px 0 0;padding:16px 18px;border-radius:var(--r-lg,8px);
 background:var(--panel,#0c1322);border:1px solid var(--line,#1e293b)}
.pu-cx h2{display:flex;align-items:center;justify-content:space-between;gap:12px;
 margin:0;font:600 15px/1.3 var(--font-display,inherit)}
.pu-cx p{margin:6px 0 0;font-size:12.5px;line-height:1.6;color:var(--text-muted,#a3b1c6)}
.pu-tag{flex:0 0 auto;padding:2px 9px;border-radius:var(--r-pill,999px);
 border:1px solid var(--line-strong,#2a3a55);font:500 11px/1.5 var(--font-display,inherit);
 color:var(--text-muted,#a3b1c6)}
.pu-linha{display:flex;gap:8px;margin:14px 0 0;flex-wrap:wrap;align-items:stretch}
.ac .pu-linha input{flex:1 1 260px;min-width:0;margin:0;padding:9px 12px;border-radius:var(--r-md,6px);
 border:1px solid var(--line-strong,#2a3a55);background:var(--panel-2,#0f1729);
 color:var(--text,#e6edf7);font:13px var(--font-mono,monospace)}
.ac .pu-linha input::placeholder{color:var(--text-dim,#72829b);font-family:var(--font-display,inherit)}
.pu-bt{padding:9px 14px;border-radius:var(--r-md,6px);border:1px solid var(--line-strong,#2a3a55);
 background:var(--panel-2,#0f1729);color:var(--text,#e6edf7);font:inherit;font-size:13px;
 cursor:pointer}
.pu-bt:hover{border-color:var(--accent-line,#2a3d57)}
.pu-bt:focus-visible,.ac .pu-linha input:focus-visible{outline:2px solid var(--accent,#4DA3FF);outline-offset:2px}
.ac .pu-linha .ui-fav{flex:0 0 auto;margin:0}
.pu-laudo{margin:10px 0 0;font-size:12.5px;min-height:18px}
.pu-laudo.ok{color:var(--success,#5BC57F)}
.pu-laudo.ruim,.ac .msg.ruim{color:var(--perigo,#E96A5C)}
.pu-det{display:block;margin-top:3px;font:11.5px var(--font-mono,monospace);
 color:var(--text-dim,#72829b);overflow-wrap:anywhere}
.pu-anel{margin:14px 0 0;font-size:12px;line-height:1.55;color:var(--text-muted,#a3b1c6)}
.pu-acoes{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;
 margin:20px 0 0;padding-top:16px;border-top:1px solid var(--line,#1e293b)}
.pu-acoes .bt{margin:0}
.pu-envio-txt p{margin:0 0 10px;font-size:13px;line-height:1.6;color:var(--text-muted,#a3b1c6)}
.pu-envio-txt code{font:12px var(--font-mono,monospace);color:var(--text,#e6edf7)}
.pu-envio-acoes{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:10px;margin:16px 0 0}
.pu-envio-acoes .bt{margin:0}
.pu-envio-estado{margin:6px 0 0;font-size:12.5px;color:var(--text-muted,#a3b1c6)}
"""

PAGINA = u"""<!doctype html><html><head><meta charset="utf-8">
<title>Primeiro uso &middot; Local Suite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>@CSS@</style></head><body><div class="ac">
<div class="ac-lang"><span data-radai-idiomas></span></div>
<h1 data-radai-frase>Seu ponto de partida</h1>
<p class="pp" data-radai-frase>Informe seu nome ou o da clínica para continuar.</p>

<ol class="pu-passos">
 <li class="feito"><span class="n">1</span><span data-radai-frase>Termos de uso</span></li>
 <li class="agora" id="pu_passo_envio"><span class="n">2</span><span data-radai-frase>Conexões externas</span></li>
 <li><span class="n">3</span><span data-radai-frase>Identificação da instalação</span></li>
</ol>

<section class="pu-cx" aria-labelledby="pu_te">
 <h2><span id="pu_te" data-radai-frase>Conexões externas</span>
  <button class="pu-bt" type="button" id="pu_envio_rever" data-radai-frase>Rever a escolha</button></h2>
 <p class="pu-envio-estado" id="pu_envio_estado" aria-live="polite"></p>
</section>

<template id="pu_envio_modelo"><div class="pu-envio-txt">
 <p data-radai-frase>A Local Suite pode se conectar ao GitHub e ao espelho dos desenvolvedores para consultar versões, baixar atualizações e instalar componentes.</p>
 <p data-radai-frase>Cada conexão envia o endereço IP desta estação, a versão do programa e a identificação da suíte. Imagens, nomes e identificadores de pacientes nunca saem da estação.</p>
 <p data-radai-frase>Sem a sua permissão, nenhuma conexão externa é feita. Atualizações e plugins passam a ser instalados por arquivo .zip. Você pode mudar a escolha em Configurações, na seção Geral.</p>
 <div class="pu-envio-acoes">
  <button class="ui-bt op" type="button" data-envio="0" data-radai-frase>Não enviar dados adicionais</button>
  <button class="ui-bt pri" type="button" data-envio="1" autofocus data-radai-frase>Permitir conexões</button>
 </div>
</div></template>

<section class="pu-cx" id="rebuild" aria-labelledby="pu_origem">
 <h2 id="pu_origem" data-radai-frase>Identificação da instalação</h2>
 <p data-radai-frase>Este nome aparecerá na tela inicial desta instalação.</p>
 <div class="pu-linha">
  <label for="pu_clinica" data-radai-frase>Seu nome ou o da clínica</label>
  <input id="pu_clinica" maxlength="60" autocomplete="off" type="text" required
         aria-describedby="pu_previa pu_msg" dir="auto">
 </div>
 <p id="pu_previa" aria-live="polite" translate="no" dir="auto"></p>
</section>

<section class="pu-cx" aria-labelledby="pu_t" id="pu_cx_pasta">
 <h2><span id="pu_t" data-radai-frase>Pasta favorita</span><span class="pu-tag" data-radai-frase>Opcional</span></h2>
 <p data-radai-frase>Escolha a pasta onde chegam as TCs de simulação. Os seletores de pasta abrem nela, e é nela que o Vigia procura os exames.</p>
 <div class="pu-linha">
  <input id="pu_pasta" type="text" spellcheck="false" autocomplete="off" aria-labelledby="pu_t" placeholder="Nenhuma pasta selecionada">
  @FAV@
  <button class="pu-bt" type="button" id="pu_procurar" data-radai-frase>Procurar…</button>
 </div>
 <div class="pu-laudo" id="pu_laudo" aria-live="polite"></div>
</section>

@WATCHER@

<p class="pu-anel" data-radai-frase>Os contornos em anel saem no padrão Eclipse / Monaco. Usa Xio / Focal? Ajuste em Configurações, na seção Geral.</p>

<div class="pu-acoes">
 <button class="pu-bt" id="pu_pular" hidden type="button" data-radai-frase>Pular por agora</button>
 <button class="bt" id="pu_salvar" disabled type="button" data-radai-frase>Salvar e continuar</button>
</div>
<p class="msg" id="pu_msg" aria-live="polite"></p>
<p class="mini" data-radai-frase>Você pode mudar a pasta favorita em Configurações, na seção Geral.</p>
</div><script>
(function(){
 var DE = (function(){
  var p = new URLSearchParams(location.search).get('de') || '', n = '';
  for (var k = 0; k < p.length; k++) {
   var cc = p.charCodeAt(k);
   if (cc === 9 || cc === 10 || cc === 13) { continue; }
   n += (cc === 92) ? '/' : p.charAt(k);
  }
  if (n.indexOf('/primeiro-uso') === 0) { return '/'; }
  return (n.charAt(0) === '/' && n.charAt(1) !== '/') ? n : '/';
 })();
 var salvar = document.getElementById('pu_salvar');
 var pular = document.getElementById('pu_pular');
 var pasta = document.getElementById('pu_pasta');
 var procurar = document.getElementById('pu_procurar');
 var laudoEl = document.getElementById('pu_laudo');
 var msg = document.getElementById('pu_msg');
 function traduzir(){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 var ERRO_DA_PASTA = {
  nao_existe: 'A pasta não existe ou não está acessível desta máquina.',
  sem_leitura: 'Sem permissão para ler esta pasta.',
  erro: 'Não consegui conferir a pasta.'
 };
 function frase(el, txt, classe, detalhe){
  el.className = el.className.replace(/ ?(ok|ruim)/g, '') + (classe ? ' ' + classe : '');
  var h = '<span data-radai-frase></span>';
  if(detalhe) h += ' <code class="pu-det" data-radai-t="1" translate="no"></code>';
  if(window.uiHTML) window.uiHTML(el, h); else el.innerHTML = h;
  el.querySelector('span').textContent = txt;
  if(detalhe) el.querySelector('code').textContent = detalhe;
  traduzir();
 }
 function post(url, corpo){
  return fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
                     body: JSON.stringify(corpo || {})})
   .then(function(r){ return r.json() });
 }
 function mostrarLaudo(l){
  if(!l || l.vazio){ frase(laudoEl, ''); return }
  if(l.existe && l.leitura) frase(laudoEl, '');
  else frase(laudoEl, ERRO_DA_PASTA[l.codigo] || 'Pasta recusada.', 'ruim', l.detalhe || '');
 }
 procurar.hidden = (typeof window.uiExplorador !== 'function');
 procurar.addEventListener('click', function(){
  if(typeof window.uiExplorador !== 'function') return;
  window.uiExplorador({titulo: 'Pasta favorita', origem: procurar, inicial: pasta.value.trim(),
   aoUsar: function(c){ pasta.value = c || ''; mostrarLaudo(null); frase(msg, '') }});
 });
 pasta.addEventListener('input', function(){ mostrarLaudo(null); frase(msg, '') });
 function enviar(corpo){
  salvar.disabled = true; pular.disabled = true;
  post('/api/primeiro-uso', corpo).then(function(d){
   if(d && d.ok){ location.href = DE; return }
   salvar.disabled = false; pular.disabled = false;
   if(d && d.laudo){
    mostrarLaudo(d.laudo);
    if(window.uiErroCampo) window.uiErroCampo(pasta);
    frase(msg, 'Nada foi gravado: confira a pasta acima.', 'ruim');
   } else {
    frase(msg, (d && d.erro) || 'Não consegui gravar.', 'ruim');
    if(window.uiErroCampo && d && d.erro) window.uiErroCampo(clinica);
   }
  }).catch(function(){
   salvar.disabled = false; pular.disabled = false;
   frase(msg, 'Não consegui gravar.', 'ruim');
  });
 }
 var clinica = document.getElementById('pu_clinica'), mudouRebuild = false;
 var pastaInicial = '', mandaWatcher = false;
 document.getElementById('pu_cx_watcher').addEventListener('input', function(){ mandaWatcher = true });
 function mostrarRebuild(){
  var nome = clinica.value.trim().replace(/\\s+/g, ' ');
  document.getElementById('pu_previa').textContent = (nome ? nome + ' • ' : '') + 'In-house rebuild from @ORIGEM@';
 }
 clinica.addEventListener('input', function(){
  mudouRebuild = true; mostrarRebuild(); frase(msg, '');
 });
 clinica.addEventListener('keydown', function(e){
  if(e.key === 'Enter' && !e.isComposing){ e.preventDefault(); salvar.click() }
 });
 salvar.addEventListener('click', function(){
  if(!clinica.value.trim()){
   frase(msg, 'Informe seu nome ou o da clínica para continuar.', 'ruim');
   clinica.focus();
   if(window.uiErroCampo) window.uiErroCampo(clinica);
   return;
  }
  var dados = {rebuild:{ativo:true, clinica:clinica.value}};
  if(pasta.value !== pastaInicial) dados.pasta = pasta.value;
  if(mandaWatcher && window.radaiWatcher){
   var w = window.radaiWatcher.valores('pu_');
   dados.watcher = {ligar: w.ao_abrir, dias: w.dias, busca_min: w.busca_min};
  }
  enviar(dados);
 });
 pular.addEventListener('click', function(){ enviar({pular: true}) });
 var envioEstado = document.getElementById('pu_envio_estado');
 var rever = document.getElementById('pu_envio_rever');
 function pintarEnvio(v){
  rever.hidden = (v === null || v === undefined);
  var passo = document.getElementById('pu_passo_envio'), prox = passo ? passo.nextElementSibling : null;
  if(passo) passo.className = rever.hidden ? 'agora' : 'feito';
  if(prox) prox.className = rever.hidden ? '' : 'agora';
  frase(envioEstado, v === true ? 'Permitidas: consulta de versões, atualizações e plugins pela internet.'
   : v === false ? 'Desligadas: nada sai desta estação. Atualizações e plugins por arquivo .zip.'
   : 'Aguardando a sua escolha.');
 }
 function perguntarEnvio(){
  if(typeof window.uiModal !== 'function') return;
  var no = document.getElementById('pu_envio_modelo').content.firstElementChild.cloneNode(true);
  var respondeu = false, md = null;
  function responder(sim){
   if(respondeu) return; respondeu = true;
   post('/api/primeiro-uso/envio', {envio: sim}).then(function(d){
    pintarEnvio(d && d.ok ? d.envio : null);
    if(!(d && d.ok)) frase(msg, (d && d.erro) || 'Não consegui gravar.', 'ruim');
   }).catch(function(){ pintarEnvio(null); frase(msg, 'Não consegui gravar.', 'ruim') });
  }
  no.querySelectorAll('[data-envio]').forEach(function(b){
   b.addEventListener('click', function(){ responder(b.getAttribute('data-envio') === '1'); if(md) md.fechar() });
  });
  // GUARDA: fechar a pergunta pelo X, pelo Esc ou por fora conta como recusa.
  md = window.uiModal({titulo: 'Conexões externas', no: no, largura: 560,
                       aoFechar: function(){ responder(false) }});
 }
 rever.addEventListener('click', perguntarEnvio);
 fetch('/api/primeiro-uso').then(function(r){ return r.json() }).then(function(d){
  pastaInicial = d.pasta || '';
  if(!pasta.value) pasta.value = pastaInicial;
  if(!mudouRebuild) clinica.value = d.rebuild.clinica;
  pular.hidden = !d.rebuild.clinica;
  // GUARDA: em estação já configurada, a caixa só vale se a pessoa mexer nela; sem isso, trocar a pasta ligaria o Watcher sem ninguém dizer sim.
  if(!mandaWatcher && window.radaiWatcher){
   var w = d.watcher || {};
   mandaWatcher = !d.feito && w.aprovado === null;
   window.radaiWatcher.preencher('pu_', {ao_abrir: w.aprovado === null ? !d.feito : w.aprovado && w.ao_abrir,
                                         dias: w.dias, busca_min: w.busca_min});
  }
  salvar.disabled = false;
  mostrarRebuild();
  var v = d ? d.envio : null;
  pintarEnvio(v);
  if(v === null || v === undefined) perguntarEnvio();
  else if(!clinica.value) clinica.focus();
 }).catch(function(){ frase(msg, 'Não consegui conferir a identificação. Reabra esta tela.', 'ruim') });
})();
</script></body></html>"""


def pagina():
    css = CSS
    try:
        import radai_consent
        css = radai_consent.CSS_ACEITE + CSS
    except Exception:
        pass
    try:
        import radai_ui
        css = radai_ui.TOKENS + css
    except Exception:
        pass
    import radai_watcher_tela
    p = com_canto(PAGINA.replace(u"@CSS@", css).replace(u"@WATCHER@", radai_watcher_tela.primeiro_uso_html()))
    try:
        import radai_ui as _ui
        p = _ui.aplicar(p.replace(u"@FAV@", _ui.botao_favorita(u"pu_pasta")))
    except Exception:
        p = p.replace(u"@FAV@", u"")
    p = radai_watcher_tela.aplicar(p)
    try:
        import radai_languages as _idi
        p = _idi.so_traduzir(p)
    except Exception:
        pass
    return p.replace("@ORIGEM@", radai_config.ORIGEM_SUITE)


def montar(app, caminho, modelo=u"", registrar=None, recarregar=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse

    from fastapi.responses import RedirectResponse

    from urllib.parse import quote
    import radai_consent


    @app.middleware("http")
    async def _desvio_da_porta(request, call_next):
        rota = request.url.path.rstrip("/") or "/"
        pagina_local = (request.method == "GET" and rota != ROTA
                        and rota not in radai_consent.LIVRES and not rota.startswith("/api/")
                        and "." not in rota.rsplit("/", 1)[-1])
        iniciar = request.method == "POST" and rota in INICIAR
        if pagina_local or iniciar:
            try:
                dados = estado(caminho)
            except Exception:
                return JSONResponse({"erro": "Não consegui conferir a identificação. Reabra esta tela."},
                                    status_code=503)
            if not dados["rebuild"]["clinica"]:
                if iniciar:
                    return JSONResponse({"erro": ERRO_NOME, "destino": ROTA}, status_code=409)
                destino = rota + ("?" + request.url.query if request.url.query else "")
                return RedirectResponse(ROTA + "?de=" + quote(destino, safe="/"), status_code=303)
            if rota in PORTAS and not dados["feito"]:
                return RedirectResponse(ROTA + "?de=" + rota, status_code=303)
        return await call_next(request)

    @app.get(ROTA, response_class=HTMLResponse)
    def _tela():
        return pagina()

    @app.get(ROTA_API)
    def _estado():
        return estado(caminho)

    @app.post(ROTA_API + "/envio")
    async def _gravar_envio(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        permitir = isinstance(c, dict) and c.get("envio") is True
        ok, r = gravar_envio(caminho, permitir, modelo=modelo)
        if not ok:
            return JSONResponse(r, status_code=400)
        if registrar:
            try:
                registrar(linha_do_registro(r))
            except Exception:
                pass
        return r

    @app.post(ROTA_API)
    async def _gravar(request: Request):
        try:
            c = await request.json() or {}
        except Exception:
            c = {}
        if not isinstance(c, dict):
            c = {}
        ok, r = gravar(caminho, c.get("pasta"), modelo=modelo,
                       pular=c.get("pular") is True, rebuild=c.get("rebuild"), watcher=c.get("watcher"))
        if not ok:
            return JSONResponse(r, status_code=400)
        if registrar:
            try:
                registrar(linha_do_registro(r))
            except Exception:
                pass
        if recarregar and r.get("mudou"):
            try:
                recarregar()
            except Exception:
                pass
        if r.get("watcher") and r.get("mudou"):
            try:
                import radai_rodadas
                radai_rodadas.ligar(log=registrar)
            except Exception:
                pass
        return r

    return app
