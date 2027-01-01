# -*- coding: utf-8 -*-
"""Rodar segmentação anatômica: a página do Rodar agora em modo estudo, e o que a tabela dela pergunta ao servidor."""
import os
import re

TITULO = u"Rodar segmentação anatômica"
FRASE = (u"Segmenta toda a anatomia que a imagem tem. Você escolhe as séries; as regiões e as estruturas são "
         u"reconhecidas na primeira etapa.")
AJUDA = (
    u"Escolha a pasta do exame, marque as séries e adicione à fila. Quem inicia, pausa e cancela é a barra à direita.",
    u"Não há protocolo para escolher: a primeira etapa reconhece as regiões e a estação contorna toda a anatomia delas.",
    u"O estudo é um rascunho sujeito a revisão médica.",
)
AJUDA_DA_LISTA = (
    u"Enquanto uma série processa, ela fica travada para todas as estações.",
    u"O estudo pronto só é trocado depois que o novo termina inteiro.",
)


TEMPOS = (
    ("CT", ("torax",), u"50 min ou mais"),
    ("CT", ("cabeca_pescoco",), u"35 a 45 min"),
    ("CT", ("pelve",), u"21 a 23 min"),
    ("MR", ("cranio",), u"2 a 5 min"),
)

NAO_ABRE = u"O Estudo de caso não abre esta série."
RECUSAS = {
    "ZIP": u"Extraia o .zip numa pasta: o estudo precisa das imagens para abrir.",
    "UNEVEN_SLICES": u"O Estudo de caso não abre esta série: cortes irregulares, faltando ou inclinados.",
    "NO_POSITION": u"O Estudo de caso não abre esta série: ela não diz a posição das imagens no paciente.",
    "MIXED_SERIES": u"O Estudo de caso não abre esta série: há imagens de séries diferentes misturadas.",
    "SERIES_LIMIT": u"O Estudo de caso não abre esta série: ela é grande demais.",
    "ENHANCED": u"O Estudo de caso não abre esta série: formato Enhanced.",
}

PELVES = (
    ("", u"Nada a mais", False),
    ("prostata", u"Próstata e vesículas", False),
    ("loja_prostatica", u"Loja prostática", True),
    ("pelve_ginecologica", u"Útero", True),
)

CSS = u"""<style id="er-css">
.rc-cards.er-topo{grid-template-columns:minmax(230px,.56fr) minmax(0,1fr)}
@media (max-width:900px){.rc-cards.er-topo{grid-template-columns:1fr}}
.er-quadro{display:grid;align-content:center;gap:7px;padding:13px 16px;border:1px solid var(--line);
 border-radius:var(--r-xl);background:var(--panel);font-size:13px;line-height:1.45;color:var(--text-muted)}
.er-quadro p{margin:0}.er-quadro b{color:var(--text)}
.er-tempos{display:flex;flex-wrap:wrap;gap:2px 16px}
.er-tempos .t{color:var(--mod-recon,#31D0AA);white-space:nowrap}
.er-nota{display:block;margin-top:3px;font-size:11.5px;line-height:1.4;color:var(--text-muted)}
.er-nota.av{color:var(--warn)}
.er-sit{display:block;line-height:1.35}
.er-sit.ok{color:var(--success)}.er-sit.av{color:var(--warn)}.er-sit.nao{color:var(--text-dim)}
#tab td.er-c{width:1%;white-space:nowrap}
#tab td.er-c .tec2{display:block;margin-top:2px}
#tab td.acoes .acoes-bts{display:flex;flex-direction:column;align-items:stretch;gap:5px}
#tab td.acoes{width:128px}
#tab td.er-s{width:150px}
#tab a.mini{display:block;box-sizing:border-box;padding:5px 11px;border:1px solid var(--line-strong);border-radius:var(--r-md);
 background:var(--panel-2);color:var(--text);font-size:12px;font-weight:600;line-height:1.35;text-align:center;text-decoration:none}
#tab a.mini:hover{border-color:var(--accent)}
#tab a.mini:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#ft_linha #ft_mod{margin-top:4px}
#tab.p4-estreito :is(#ft_cx tr,tr[id^=linha_],tr[id^=ciclo_]):not([hidden]){
 grid-template-columns:minmax(0,1.2fr) 84px 66px minmax(0,1.85fr) 78px minmax(0,1.05fr)}
#tab.p4-estreito tr>td[colspan="7"]{display:block}
#tab.p4-estreito tr[id^=linha_]>td.acoes{grid-column:1/-1}
#tab.p4-estreito tr[id^=linha_]>td.acoes .acoes-bts{flex-flow:row wrap}
#tab.p4-estreito tr[id^=ciclo_]>td[colspan]{grid-column:3/-1}
#tab.p4-estreito tr[aria-busy]>td[colspan]{grid-column:5/-1}
.er-pelve{flex:1 0 100%;min-width:0;margin:0;padding:10px 0 0;border:0;border-top:1px solid var(--accent-line)}
.er-pelve legend{float:left;width:100%;margin:0 0 7px;padding:0;color:var(--text);font-weight:600}
.er-op{display:flex;flex-wrap:wrap;gap:6px;clear:both}
.er-op label{display:inline-flex;align-items:center;gap:7px;margin:0;padding:6px 12px;border:1px solid var(--line-strong);
 border-radius:999px;background:var(--panel-2);color:var(--text-muted);font:500 12.5px/1.3 var(--font-display);
 text-transform:none;letter-spacing:0;cursor:pointer}
.er-op input{width:14px;height:14px;margin:0;padding:0;accent-color:var(--mod-recon,#31D0AA)}
.er-op label:has(input:checked){border-color:var(--mod-recon,#31D0AA);color:var(--text);background:var(--mod-recon-fraco)}
.er-op label:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:2px}
.er-op label:has(input:disabled){opacity:.5;cursor:default}
.er-falta{margin:7px 0 0;font-size:11.5px;color:var(--text-muted)}
</style>"""

JS = u"""<script id="er-js">
var LT_ESTUDO = true;
(function(){
 var EST = {}, LISTA = 0, PENDE = false, FILA = '', PELVE = '';
 var pintar = pintarTabela, corpo = payloadDaSerie, posso = podeVoltarAoCarrinho, dentro = porNoCarrinho, verImagens = verNoPasso4;
 function f(t){ return '<span data-radai-frase>' + esc(t) + '</span>' }
 function est(s){ return EST[chaveDe(s)] || (EST[chaveDe(s)] = {}) }
 function quando(seg){
  var d = new Date(seg * 1000); function z(n){ return (n < 10 ? '0' : '') + n }
  return z(d.getDate()) + '/' + z(d.getMonth() + 1) + ', ' + z(d.getHours()) + ':' + z(d.getMinutes());
 }
 function estado(s){
  var e = est(s), na = e.fila || {};
  if(s.zip) return {cod: 'recusa', frase: 'Não se aplica', nota: 'Extraia o .zip numa pasta: o estudo precisa das imagens para abrir.'};
  if(e.motivo) return {cod: 'recusa', frase: 'Não se aplica', nota: e.motivo};
  if(na.estado === 'rodando') return {cod: 'fila', frase: 'processando'};
  if(na.estado === 'esperando') return {cod: 'fila', frase: 'na fila'};
  if(s.situacao === 'processando') return {cod: 'fila', frase: 'em processamento', det: s.detalhe};
  if(na.estado === 'falhou') return {cod: 'falhou', frase: 'não terminou', nota: na.tela};
  if(e.pronto) return {cod: 'pronto', frase: 'estudo pronto', det: quando(e.pronto)};
  return {cod: 'livre', frase: 'livre'};
 }
 function livre(s){ var c = estado(s).cod; return c !== 'recusa' && c !== 'fila' }

 modoDe = function(){ return 'auto' };
 celulaModo = function(){ return '' };
 _achadosAPedir = function(){ return [] };
 situacoesDe = function(s){
  if(s.carregando) return ['Lendo os cortes da série…'];
  return [s.incompleta ? 'não pode ser selecionada' : estado(s).frase];
 };
 podeVoltarAoCarrinho = function(s){ return estado(s).cod === 'livre' && !jaEnviada(s) };
 porNoCarrinho = function(s, sim){ if(!sim || livre(s)) dentro(s, sim) };
 payloadDaSerie = function(s){
  var d = corpo(s); d.modo = 'auto'; d.estudo_anatomico = true; d.pelve_do_estudo = PELVE; return d;
 };
 verNoPasso4 = function(i){
  var s = SERIES[i], tem = s && s.tem_rs; if(!s) return;
  s.tem_rs = false; try{ verImagens(i) }finally{ s.tem_rs = tem }
 };
 marcar = function(v){
  SERIES.forEach(function(s){
   if(s.carregando || s.b === null || s.bilhete === null || s._fora || (v && (estado(s).cod !== 'livre' || !_aparece(s)))) return;
   VISTAS[chaveDe(s)] = true; porNoCarrinho(s, !!v);
  });
  sincronizarIncl(); pintarTabela();
 };
 // GUARDA: o estudo não troca nem apaga o RTSTRUCT da série; por isso aqui não há a pergunta de substituir.
 rodar = function(){
  if(ENVIANDO_PARA_FILA) return;
  var sel = incluidas().filter(livre);
  if(sel.some(function(s){ return !!s.busca_do_lote })){ cartMsg(uiMolde('Lendo os cortes da série…', []), false); return }
  if(!sel.length){ cartMsg(f('Inclua pelo menos uma série na tabela acima.'), false); uiTremer(el('btrodar')); return }
  mandarParaAFila(sel);
 };
 linhaDoCiclo = function(k){
  var itens = CICLOS[k].itens, s = SERIES[itens[0]];
  return '<tr class="fase" id="ciclo_' + k + '">' + quem(s) + '<td class="er-c">' + esc(dataBr(s.date)) + '<span class="tec2">' + sigla(s) + '</span></td>'
   + '<td colspan="5"><button type="button" class="ciclo-bt" onclick="ltAbrirCiclo(' + k + ')"><i aria-hidden="true">▸</i><span class="ciclo-t"></span></button>'
   + '<span class="ciclo-n"></span></td></tr>';
 };
 function sigla(s){ return {CT: f('TC'), MR: f('RM')}[modalidadeDe(s)] || '—' }
 function quem(s){ return '<td>' + (s.nome ? '<b>' + esc(s.nome) + '</b><br><span class="tec2">' + esc(s.pid) + '</span>' : esc(s.pid)) + '</td>' }
 function nota(t, av){ return t ? '<span class="er-nota' + (av ? ' av' : '') + '" data-radai-frase>' + esc(t) + '</span>' : '' }
 linhaDaSerie = function(i){
  var s = SERIES[i]; if(!s) return '';
  var comeco = quem(s) + '<td class="er-c">' + esc(dataBr(s.date)) + '<span class="tec2">' + sigla(s) + '</span></td>'
   + '<td class="er-c">' + esc(s.cortes) + '<span class="tec2">' + (s.espessura_mm != null ? Number(s.espessura_mm).toFixed(2).replace('.', ',') + ' mm' : '—') + '</span></td>';
  if(s.carregando || s.incompleta) return '<tr id="linha_' + i + '" aria-busy="' + !!s.carregando + '">' + comeco + '<td>' + esc(s.desc || '')
   + '</td><td class="serie"></td><td colspan="2">' + f(s.recusa || 'Lendo os cortes da série…') + '</td></tr>';
  var e = est(s), q = estado(s), marcada = !!INCL[i], bts = '';
  var rm = e.cranio ? (!e.t1 ? nota('Não é T1: roda só a anatomia geral.', 1)
   : e.neuro ? nota('T1: neuroanatomia pelo NEURO RT.')
   : nota('Sem o NEURO RT, roda só a anatomia geral.', 1) + '<a class="er-nota" href="/neuro/instalar" data-radai-frase>Instalar o NEURO RT</a>') : '';
  var melhor = s.sugerida ? '<span class="er-nota" style="color:var(--success)" data-radai-frase>melhor reconstrução deste exame</span>'
   : s.media_4d ? nota('média das fases do 4D') : '';
  function bt(acao, frase, classe, trava){
   return '<button type="button" class="mini' + (classe || '') + '"' + (trava ? ' disabled' : ' onclick="' + acao + '"') + '>' + frase + '</button>';
  }
  if(e.pronto && s.b && q.cod !== 'recusa') bts += '<a class="mini" href="/estudo/caso?b=' + encodeURIComponent(s.b) + '" data-radai-frase>Abrir o estudo</a>';
  bts += marcada ? bt('alternar(' + i + ')', '<span aria-hidden="true">&#10003;</span> ' + f('selecionada'), ' dentro')
   : bt('alternar(' + i + ')', f(q.cod === 'pronto' ? 'refazer' : q.cod === 'falhou' ? 'tentar de novo' : 'selecionar'), '', !livre(s));
  if(q.cod === 'falhou') bts += bt("radaiTfAbrirAba('log', true)", f('ver o registro'));
  if(s.b) bts += '<button type="button" class="mini" id="vi_' + i + '" onclick="verNoPasso4(' + i + ')" data-radai-frase>'
   + (PREV_ABERTA[chaveDe(s)] ? 'fechar visualizador' : 'ver imagens') + '</button>';
  return '<tr id="linha_' + i + '"' + (marcada ? ' class="linhaon"' : '') + '>' + comeco
   + '<td class="desc"><div class="desc-cx"><span class="desc-t" data-radai-t="1" title="' + esc(s.desc) + '">' + esc(s.desc) + '</span></div>' + melhor + rm + '</td>'
   + '<td class="serie">' + celulaSerie(i) + '</td>'
   + '<td class="er-s"><span class="er-sit ' + ({pronto: 'ok', falhou: 'av', recusa: 'nao', fila: 'av'}[q.cod] || 'nao') + '">' + f(q.frase) + '</span>'
   + (q.det ? '<span class="tec2">' + esc(q.det) + '</span>' : '') + nota(q.nota) + '</td>'
   + '<td class="acoes"><span class="acoes-bts">' + bts + '</span></td></tr>';
 };
 pintarTabela = function(){
  pintar();
  var t = el('tab_corpo');
  if(!SERIES.length && !(window.CURTAS || []).length && t.rows[0]) t.rows[0].cells[0].innerHTML
   = f('Nenhuma série escolhida ainda. Comece pelo passo 1. Servem TC de qualquer região e RM.');
  t.querySelectorAll('td[colspan="10"]').forEach(function(c){ c.colSpan = 7 });
  conferir();
 };
 function pedir(L, cabecalho){
  return fetch('/api/estudo/rodar/series', {method: 'POST', headers: {'Content-Type': 'application/json'},
   body: JSON.stringify({cabecalho: !!cabecalho, series: L.map(function(s){ return {pasta: s.pasta, uid: s.uid, modalidade: s.modalidade} })})})
   .then(function(r){ return r.json() }).then(function(d){
    var mudou = false;
    (d.series || []).forEach(function(n, k){
     var s = L[k], e = est(s), antes = JSON.stringify(e);
     Object.assign(e, n); if(JSON.stringify(e) !== antes) mudou = true;
     if(noCarrinho(s) && (!livre(s) || (estado(s).cod === 'pronto' && !e.pedida))) porNoCarrinho(s, false);
    });
    return mudou;
   });
 }
 function repintar(){ sincronizarIncl(); pintarTabela() }
 // GUARDA: a leitura dos cabeçalhos vai uma série por vez, para uma pasta grande na rede não segurar a tela.
 function conferir(){
  if(PENDE) return;
  var prontas = SERIES.filter(function(s){ return !s.carregando && !s.incompleta && !s.zip && s.uid });
  var novas = prontas.filter(function(s){ return est(s).vista === undefined });
  if(novas.length){
   PENDE = true;
   pedir(novas).then(function(){ novas.forEach(function(s){ est(s).vista = 0 }) }, function(){ novas.forEach(function(s){ est(s).vista = 0 }) })
    .then(function(){ PENDE = false; repintar() });
   return;
  }
  var s = prontas.find(function(s){ return est(s).vista === 0 });
  if(!s) return;
  PENDE = true; est(s).vista = 1;
  pedir([s], true).catch(function(){ return false }).then(function(mudou){ PENDE = false; if(mudou) repintar(); else conferir() });
 }
 var alternarSerie = alternar;
 alternar = function(i){ var s = SERIES[i]; if(s) est(s).pedida = !noCarrinho(s); alternarSerie(i) };

 document.addEventListener('change', function(ev){ if(ev.target.name === 'er_pelve') PELVE = ev.target.value });
 fetch('/api/estudo/rodar/opcoes').then(function(r){ return r.json() }).then(function(d){
  if(d.pelve !== false) return;
  document.querySelectorAll('[data-er-patch]').forEach(function(i){ i.disabled = true });
  el('er_falta').hidden = false;
 }).catch(function(){});
 document.addEventListener('DOMContentLoaded', function(){
  pintarTabela();
  var fila = window.radaiFilaPintar; if(!fila) return;
  window.radaiFilaPintar = function(d){
   fila(d);
   var assina = JSON.stringify(((d && d.cards) || []).filter(function(c){ return (c.detalhe || {}).estudo_anatomico }).map(function(c){ return [c.id, c.estado] }));
   if(assina === FILA) return;
   FILA = assina;
   var L = SERIES.filter(function(s){ return !s.carregando && !s.incompleta && !s.zip && s.uid });
   if(L.length) pedir(L).then(function(mudou){ if(mudou) repintar() }, function(){});
  };
 });
})();
</script>"""


def _frase(texto, classe=u""):
    import html
    return u'<span%s data-radai-frase>%s</span>' % (u' class="%s"' % classe if classe else u"", html.escape(texto))


def duracao(segundos):
    minutos = max(1, int(round(segundos / 60.0)))
    return u"%d min" % minutos if minutos < 60 else u"%d h %02d min" % divmod(minutos, 60)


def _tempos():
    import radai_estudo_indice
    import radai_modes
    try:
        medidos = [t for t in radai_estudo_indice.tempos() if t["regioes"]][:4]
    except Exception:
        medidos = []

    def item(modalidade, regioes, tempo):
        nomes = u", ".join(_frase(radai_modes.ROTULO_REGIAO.get(r, r)) for r in regioes)
        return u"<span>%s%s %s</span>" % (_frase(u"RM") + u" " if modalidade == "MR" else u"", nomes, tempo)

    vistas = {(t["modalidade"], r) for t in medidos for r in t["regioes"]}
    linhas = []
    if medidos:
        linhas.append((u"Medido nesta estação:", [item(t["modalidade"], t["regioes"], u'<span class="t" translate="no">%s</span>' % duracao(t["secs"]))
                                                 for t in medidos]))
    resto = [t for t in TEMPOS if not any((t[0], r) in vistas for r in t[1])]
    if resto:
        linhas.append((u"Medido em estação sem placa NVIDIA:", [item(m, r, _frase(tempo, u"t")) for m, r, tempo in resto]))
    return u"".join(u'<p class="er-tempos"><b data-radai-frase>%s</b>%s</p>' % (rot, u"".join(itens)) for rot, itens in linhas)


def _quadro():
    return (u'<div class="er-quadro"><p><b data-radai-frase>O RTSTRUCT da série não muda.</b> '
            u'<span data-radai-frase>O estudo é gravado à parte, em NIfTI, e abre no Estudo de caso.</span></p>%s</div>' % _tempos())


def _pelve():
    opcoes = u"".join(
        u'<label><input type="radio" name="er_pelve" value="%s"%s%s>%s</label>'
        % (cod, u" checked" if not cod else u"", u" data-er-patch" if patch else u"", _frase(nome)) for cod, nome, patch in PELVES)
    return (u'<fieldset class="er-pelve"><legend data-radai-frase>Se houver pelve, contornar também</legend>'
            u'<div class="er-op">%s</div><p class="er-falta" id="er_falta" data-radai-frase hidden>'
            u'Loja prostática e útero precisam do pacote da pelve instalado nesta estação.</p></fieldset>' % opcoes)


def cabeca():
    import radai_batch
    import radai_task_help
    import radai_ui
    return radai_ui.cabeca_de_funcao(u"rodar", TITULO, FRASE, radai_task_help.ajuda_da_tela(
        TITULO, AJUDA, radai_batch.figuras_da_ajuda("full")[:1]), u"recon3d")


def da_pagina(pagina):
    """A página do Rodar agora em modo estudo. Cada troca tem de achar o seu trecho: a página muda e isto reprova."""
    def tr(de, para, vezes=1):
        nonlocal pagina
        if pagina.count(de) != vezes:
            raise ValueError("a página do Rodar agora mudou: %s" % de[:60])
        pagina = pagina.replace(de, para)

    tr(u"<title>AutoContorno - Rodar Agora", u"<title>" + TITULO)
    tr(u'<div class="rc-cards">\n @CARREGAR@', u'<div class="rc-cards er-topo">\n @CARREGAR@' + _quadro())
    tr(u'<span data-radai-frase>Adicionar as selecionadas à fila</span>', u'<span data-radai-frase>Adicionar à fila</span>')
    tr(u'<span id="cartmsg"', _pelve() + u'<span id="cartmsg"')
    tr(u"radai_lote_rascunho_v814", u"radai_estudo_rascunho", pagina.count(u"radai_lote_rascunho_v814"))
    tr(u"radai_lote_enviadas", u"radai_estudo_enviadas", pagina.count(u"radai_lote_enviadas"))

    tr(u'<th id="ft_h_mod">Modalidade</th><th>Cortes</th><th data-radai-frase>Espessura (mm)</th>', u'<th>Cortes</th>')
    tr(u'<th class="acoes">Ações</th><th class="modo">Modo</th></tr>', u'<th class="acoes">Ações</th></tr>')
    tr(u'</div></td>\n    <td><select id="ft_mod" aria-labelledby="ft_h_mod"></select></td><td></td><td></td>',
       u'</div><select id="ft_mod" aria-label="Modalidade"></select></td><td></td>')
    tr(u'<td class="ft-pe" colspan="2">', u'<td class="ft-pe">')
    tr(u"</body>", JS + u"</body>")
    tr(u"</head>", CSS + u"</head>")
    fim = re.compile(u'<div class="rc-nota rc-gancho">.*?</div>', re.S)
    if len(fim.findall(pagina)) != 1:
        raise ValueError("a página do Rodar agora mudou: o convite do pé")
    pagina = fim.sub(lambda _: u'<div class="rc-nota rc-gancho"><span data-radai-frase>Já tem estudo pronto? Abra em:</span> '
                               u'<a href="/estudo/caso" data-radai-frase>Estudo de caso</a></div>', pagina)
    lista = re.compile(u'(id="cx2_n"></span>\\s*<span class="ui-ajuda"[^>]*>\\?<span class="ui-balao">).*?(</span></span><span class="ps-seta">)', re.S)
    if len(lista.findall(pagina)) != 1:
        raise ValueError("a página do Rodar agora mudou: a ajuda da lista")
    return lista.sub(lambda m: m.group(1) + u"".join(u"<p>%s</p>" % t for t in AJUDA_DA_LISTA) + m.group(2), pagina)




def _recusa(codigo, texto):
    import radai_estudo_formato as formato
    if not codigo:
        return u""
    if codigo in formato.MENSAGENS:
        return formato.MENSAGENS[codigo]
    return RECUSAS["ENHANCED"] if u"Enhanced" in texto else RECUSAS.get(codigo, NAO_ABRE)


def _da_rm(pasta, uid):
    """Se a RM é de crânio e em T1, pelo cabeçalho de uma imagem. Quem decide é a rodada; aqui é só o aviso."""
    import pydicom
    import radai_rt
    import radai_snc_rm
    arquivos = radai_rt.fatias_da_serie(pasta, uid, primeira=True)
    if not arquivos:
        return {}
    ds = pydicom.dcmread(str(arquivos[0]), stop_before_pixels=True, force=True,
                         specific_tags=list(radai_snc_rm._CAMPOS) + ["BodyPartExamined", "StudyDescription"])
    texto = u" ".join(str(ds.get(k, "")) for k in ("BodyPartExamined", "StudyDescription", "SeriesDescription", "ProtocolName")).upper()
    if not re.search(u"HEAD|BRAIN|SKULL|CR[AÂ]NI|ENC[EÉ]F|CEREBR|NEURO|SCH[AÄ]DEL|T[EÊ]TE|CABE[CZ]A(?!.*PESCO)", texto) or re.search(u"NECK|PESCO", texto):
        return dict(cranio=False)
    return dict(cranio=True, t1=bool(radai_snc_rm._eh_t1(ds)), neuro=bool(radai_snc_rm.disponivel()))


def situacao(serie, cabecalho=False):
    """O que a linha da tabela mostra: o estudo pronto, o pedido na fila e, com `cabecalho`, se a série serve."""
    import radai_batch
    import radai_estudo_formato as formato
    import radai_queue_state
    pasta, uid = str(serie.get("pasta") or u""), str(serie.get("uid") or u"")
    fora = dict(fila=radai_queue_state.estudo_na_fila(uid, pasta), pronto=0)
    try:
        if formato.existe(pasta, uid):
            fora["pronto"] = int(os.path.getmtime(os.path.join(formato.base(pasta, uid), "atual.json")))
    except (OSError, formato.Recusa):
        pass
    if cabecalho:
        codigo, texto = radai_batch.motivo_da_recusa(dict(pasta=pasta, uid=uid))
        fora["motivo"] = _recusa(codigo, texto)
        if not codigo and str(serie.get("modalidade") or u"").upper().startswith("MR"):
            try:
                fora.update(_da_rm(pasta, uid))
            except Exception:
                pass
    return fora


def montar(app):
    import radai_batch
    import radai_menu
    from fastapi import Request
    from fastapi.responses import HTMLResponse
    from starlette.concurrency import run_in_threadpool

    @app.get("/estudo", response_class=HTMLResponse)
    def _modulo():
        import radai_modules
        return radai_menu.aplicar(radai_modules.pagina_completa("estudo"), "estudo")

    @app.get("/estudo/rodar", response_class=HTMLResponse)
    def _rodar():
        import radai_review
        return radai_review.aplicar(radai_menu.aplicar(radai_batch._pagina(estudo=True), "estudo_rodar"))

    @app.get("/api/estudo/rodar/opcoes")
    def _opcoes():
        import radai_pelve
        return dict(pelve=bool(radai_pelve.disponivel()))

    @app.post("/api/estudo/rodar/series")
    async def _series(request: Request):
        try:
            c = await request.json()
        except ValueError:
            c = {}
        c = c if isinstance(c, dict) else {}
        pedidas = [s for s in (c.get("series") or [])[:2000] if isinstance(s, dict)]
        return dict(series=await run_in_threadpool(lambda: [situacao(s, c.get("cabecalho") is True) for s in pedidas]))
