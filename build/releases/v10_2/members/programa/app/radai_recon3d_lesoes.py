"""Metástases medidas do estudo, mostradas na Reconstrução 3D com o painel do NEURO RT."""

HTML = u'<section id="r3_lesoes" class="nl" hidden></section>'

# GUARDA: o painel e os textos dele moram no NEURO RT; sem o plugin, ou sem lesões medidas, a tela fica como estava.
JS = r"""
(function(){
 var painel = null, pedido = 0, antes = window.r3AoAbrir;
 function modulo(){
  if(window.NeuroLesions) return Promise.resolve();
  return new Promise(function(pronto, falhou){
   var s = document.createElement('script');
   s.src = '/neuro/lesions.js'; s.onload = pronto; s.onerror = falhou;
   document.head.append(s);
  });
 }
 function ler(url, tipo){
  return fetch(url).then(function(r){ if(!r.ok) throw Error(r.status); return r[tipo]() });
 }
 function cores(){
  var fora = {};
  ((window.R3M && R3M.estr) || []).forEach(function(e){
   if(e.nome === 'Metastasis_ai') fora.lesion = e.cor;
   if(e.nome === 'BrainVessels_ai') fora.vessel = e.cor;
  });
  return fora;
 }
 function levar(posicao){
  R3_PLANOS.forEach(function(p){
   var s = r3El('r3_pos' + p.eixo);
   s.value = String(Math.round(posicao[p.eixo] * Number(s.max)));
   s.dispatchEvent(new Event('input'));
  });
 }
 window.r3LesoesFechar = function(){ pedido++; if(painel) painel.clear(); painel = null };
 window.r3AoAbrir = function(d){
  if(antes) antes(d);
  window.r3LesoesFechar();
  if(!/^(MR|RM)$/i.test(String(d && d.modalidade || ''))) return;
  var meu = pedido;
  ler('/api/recon3d/lesoes?b=' + encodeURIComponent(R3.b), 'json').then(function(r){
   if(!r || !r.dados || meu !== pedido) return;
   return modulo().then(function(){
    if(meu !== pedido) return;
    var controle = {get aborted(){ return meu !== pedido }};
    return NeuroLesions.show({
     host: r3El('r3_lesoes'), data: r.dados, colors: cores(), acquired: r.adquirido, signal: controle,
     load: function(nome){ return ler(r.base + encodeURIComponent(r.arquivos[nome]), 'arrayBuffer') },
     goTo: function(l){ levar(r.posicoes[r.dados.lesions.indexOf(l)]) },
     show3D: function(l){ NeuroLesions.aim(l); r3El('r3_tela3d').scrollIntoView({block:'center'}) }
    });
   }).then(function(p){ if(meu === pedido) painel = p; else if(p) p.clear() });
  }).catch(function(){});
 };
})();
"""


def ler(leitor, bilhete, uid, grade):
    """O que o painel precisa, ou {} quando a série não tem lesões medidas. `grade` só é montada quando há o que mostrar."""
    from integration.neuro_native_review import split_ticket
    achado = leitor.lesions(*split_ticket(bilhete)) if bilhete.startswith("neuro:") else leitor.lesions(series_uid=uid)
    if not achado:
        return {}
    dados, estudo, arquivos = achado
    if not dados["lesions"]:
        return {"dados": dados, "base": "", "arquivos": {}, "posicoes": [], "adquirido": None}
    base = grade()
    posicoes = [[min(1.0, max(0.0, float(i) / max(1, n - 1))) for i, n in zip(base["indices"](l["center_lps"]), base["forma"])]
                for l in dados["lesions"]]
    return {"dados": dados, "base": "/neuro/api/studies/%s/artifacts/" % estudo, "arquivos": arquivos,
            "posicoes": posicoes, "adquirido": dados.get("acquired_mm") or base["adquirido"]}
