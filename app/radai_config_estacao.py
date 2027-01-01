# -*- coding: utf-8 -*-
import json

import radai_config

TETO_DO_CORPO = 2 * 1024 * 1024

MARCA_GERAL = u"@GERAL_ESTACAO@"
MARCA_SECAO = u"@SECAO_ESTRUTURAS@"
MARCA_CSS = u"@CSS_ESTACAO@"
MARCA_JS = u"@JS_ESTACAO@"
MARCAS = (MARCA_GERAL, MARCA_SECAO, MARCA_CSS, MARCA_JS)

GERAL = u"""
  <div class="est-bloco">
   <div class="est-rot" data-radai-frase>Pasta favorita</div>
   <p class="est-frase" data-radai-frase>Escolha ou altere a pasta usada como ponto de partida.</p>
   <p class="est-atual" id="fav_atual" hidden><code id="fav_caminho" data-radai-t="1" translate="no"></code></p>
   <div class="linha"><a class="ui-bt op" id="cfgFavorita" href="/primeiro-uso?de=/config" data-radai-frase>Configurar pasta favorita</a></div>
  </div>

  <div id="cfg_watcher"></div>

  <div class="est-bloco">
   <div class="est-rot" id="aj_rot" data-radai-frase>Visibilidade do Escudeiro</div>
   <div class="an-ops" role="radiogroup" aria-labelledby="aj_rot">
    <button class="aj-op" type="button" role="radio" id="restaurarAjudante" aria-checked="true" tabindex="0"><b data-radai-frase>Mostrar Escudeiro</b><span data-radai-frase>O avatar fica no canto da tela e explica cada página</span></button>
    <button class="aj-op" type="button" role="radio" id="ocultarAjudante" aria-checked="false" tabindex="-1"><b data-radai-frase>Ocultar Escudeiro</b><span data-radai-frase>O avatar sai de todas as telas até você escolher mostrar de novo</span></button>
   </div>
  </div>

  <div class="est-bloco">
   <div class="est-rot" id="an_rot"><span data-radai-frase>Ajuste de contornos em anel</span><span class="est-tag" data-radai-frase>Opcional</span><span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p><b>Eclipse / Monaco</b>: o furo de um contorno em anel sai como um segundo contorno, dentro do primeiro.</p><p><b>Xio / Focal</b>: o furo é ligado à borda por uma linha divisória estreita, para o sistema que não lê o furo como contorno separado.</p><p>Nos dois, o RTSTRUCT e o que o DicomBridge exporta saem em Implicit VR Little Endian, a sintaxe de transferência padrão do DICOM.</p></span></span></div>
   <div class="an-ops" role="radiogroup" aria-labelledby="an_rot">
    <button class="an-op" type="button" role="radio" data-tps="eclipse" aria-checked="false" tabindex="0"><b translate="no">Eclipse / Monaco</b><span data-radai-frase>Anel sem linha divisória</span></button>
    <button class="an-op" type="button" role="radio" data-tps="monaco" aria-checked="false" tabindex="-1"><b translate="no">Xio / Focal</b><span data-radai-frase>Versões anteriores, ou outros que precisem de linha divisória nos anéis</span></button>
   </div>
   <p class="msg est-msg" id="an_msg" aria-live="polite"></p>
  </div>

  <div class="est-bloco">
   <div class="est-rot" id="en_rot"><span data-radai-frase>Conexões externas</span><span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p>Com as conexões permitidas, a suíte consulta versões no GitHub e no espelho dos desenvolvedores, baixa atualizações e instala plugins. Cada conexão envia o endereço IP, a versão do programa e a identificação da suíte.</p><p>Imagens, nomes e identificadores de pacientes nunca saem da estação.</p></span></span></div>
   <div class="an-ops" role="radiogroup" aria-labelledby="en_rot">
    <button class="en-op" type="button" role="radio" data-envio="1" aria-checked="false" tabindex="0"><b data-radai-frase>Permitir conexões</b><span data-radai-frase>Versões, atualizações e plugins pela internet</span></button>
    <button class="en-op" type="button" role="radio" data-envio="0" aria-checked="false" tabindex="-1"><b data-radai-frase>Não enviar dados adicionais</b><span data-radai-frase>Nada sai desta estação; atualizações e plugins por arquivo .zip</span></button>
   </div>
   <p class="msg est-msg" id="en_msg" aria-live="polite"></p>
  </div>

  <div class="est-bloco" id="gu_bloco" hidden>
   <div class="est-rot" data-radai-frase>Guia inicial</div>
   <div class="linha"><button class="ui-bt op" type="button" id="gu_ver" data-radai-frase>Ver o guia de novo</button></div>
   <label class="linha" hidden id="suiteTipsPref"><input type="checkbox" id="suiteTipsEnabled"><span id="suiteTipsCaption"></span></label>
   <span role="status" id="suiteTipsStatus"></span>
  </div>

"""

SECAO = u"""
<section class="ps-cx fechado" id="ps_estruturas" hidden>
 <h2 class="ps-cab" tabindex="0" role="button"><span class="ps-num">5</span>
  <span data-radai-frase>Estruturas e Protocolos</span>
  <span class="ps-sub" id="sub_estruturas">&#8212;</span><span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p><b>Os nomes próprios valem só no STUDY</b>, o conjunto entregue. O FULL continua com os nomes padrão, que as outras telas leem.</p><p>Cada estrutura do STUDY guarda o nome padrão na descrição, com «sugestão IA não aprovada».</p><p>Um protocolo próprio escolhe as estruturas do STUDY no PERSONALIZADO do «Rodar agora». O Vigia continua no AUTO.</p></span></span>
  <span class="ps-seta">&#9662;</span></h2>
 <div class="ps-corpo">
  <h3 class="est-cab" data-radai-frase>Definição dos nomes e cores gravados no STUDY</h3>
  <div class="est-barra">
   <select id="est_modo" data-ui-seg aria-label="Nomes no STUDY">
    <option value="padrao">Padrão</option>
    <option value="proprios">Tags próprias</option>
   </select>
   <select id="est_modal" data-ui-seg aria-label="Modalidade">
    <option value="CT">TC</option>
    <option value="MR">RM</option>
   </select>
   <input type="search" id="est_filtro" class="est-filtro" spellcheck="false" autocomplete="off" placeholder="filtrar por nome ou task" aria-label="filtrar por nome ou task">
   <label class="est-todas"><input type="checkbox" id="est_todas"><span data-radai-frase>Mostrar também as estruturas opcionais</span></label>
  </div>
  <p class="est-frase" id="est_nota"></p>
  <div class="est-tabela-cx" id="est_cx" aria-busy="true">
   <table class="est-tabela">
    <thead><tr><th scope="col" data-radai-frase>Task</th><th scope="col" data-radai-frase>Nome anatômico</th><th scope="col" data-radai-frase>Nome no STUDY</th><th scope="col" id="est_h_proprio" data-radai-frase>Nome próprio</th><th scope="col" id="est_h_cor" data-radai-frase>Cor no STUDY</th></tr></thead>
    <tbody id="est_corpo"><tr><td colspan="5" class="est-vazio"><span data-radai-frase>Abrindo a lista de estruturas…</span></td></tr></tbody>
   </table>
  </div>
  <div class="linha est-acoes">
   <span class="msg est-msg" id="est_msg" aria-live="polite"></span>
  </div>

  <h3 class="est-cab" data-radai-frase>Protocolos próprios</h3>
  <p class="est-frase" data-radai-frase>Cada protocolo é uma seleção do STUDY para uma modalidade, com uniões, expansões, anéis e estruturas vazias.</p>
  <div class="prot-lista" id="prot_lista"></div>
  <span class="msg est-msg" id="prot_lista_msg" aria-live="polite"></span>
  <div class="prot-cards">
   <button class="prot-card" type="button" id="prot_novo" aria-expanded="false" aria-controls="prot_editor">
    <span class="prot-card-ic" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" width="1em" height="1em" focusable="false"><path d="M12 5v14M5 12h14"/></svg></span>
    <span class="prot-card-txt"><span class="prot-card-tit" data-radai-frase>Novo protocolo</span><span class="prot-card-sub" data-radai-frase>Comece do zero e escolha as estruturas do STUDY.</span></span>
   </button>
   <button class="prot-card" type="button" id="prot_dup" aria-expanded="false" aria-controls="prot_padrao" hidden>
    <span class="prot-card-ic" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" width="1em" height="1em" focusable="false"><rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/></svg></span>
    <span class="prot-card-txt"><span class="prot-card-tit" data-radai-frase>Duplicar protocolo existente</span><span class="prot-card-sub" data-radai-frase>Parta de um protocolo da suíte ou de um seu e ajuste o que precisar.</span></span>
   </button>
  </div>
  <div class="prot-padrao" id="prot_padrao" hidden>
   <p class="est-frase" data-radai-frase>A cópia abre no editor com tudo o que o original tem: estruturas, uniões, expansões, anéis e estruturas vazias. Ajuste e salve com outro nome; o original não muda.</p>
   <div class="prot-padrao-lista" id="prot_padrao_lista"></div>
  </div>
  <div class="prot-editor" id="prot_editor" hidden>
   <div class="prot-campos">
    <div class="prot-campo">
     <label for="prot_nome" data-radai-frase>Nome do protocolo</label>
     <input id="prot_nome" type="text" maxlength="60" spellcheck="false" autocomplete="off">
     <div class="est-erro" id="prot_e_nome"></div>
    </div>
    <div class="prot-campo">
     <div class="est-rot" data-radai-frase>Modalidade</div>
     <select id="prot_modal" data-ui-seg aria-label="Modalidade">
      <option value="CT">TC</option>
      <option value="MR">RM</option>
     </select>
     <div class="est-erro" id="prot_e_modalidade"></div>
    </div>
   </div>
   <div class="est-rot" data-radai-frase>Estruturas selecionadas</div>
   <div class="prot-ferramentas">
    <input type="search" id="prot_busca_sel" class="est-filtro" aria-label="Buscar nas selecionadas" placeholder="Buscar nas selecionadas" autocomplete="off">
    <button type="button" id="prot_selecionadas_lote" class="bt sec" disabled><span data-radai-frase>Retirar filtradas</span><b></b></button>
   </div>
   <div class="est-tabela-cx" style="max-height:220px;overflow:auto">
    <table class="est-tabela" aria-label="Estruturas selecionadas">
     <thead><tr><th scope="col" data-radai-frase>No STUDY</th><th scope="col" class="prot-col-unir" hidden data-radai-frase>Na união</th><th scope="col" data-radai-frase>Nome anatômico</th><th scope="col" data-radai-frase>Nome no STUDY</th><th scope="col" data-radai-frase>Task</th></tr></thead>
     <tbody id="prot_selecionadas"></tbody>
    </table>
   </div>
   <p class="est-frase" data-radai-frase>PRV_DA_ai entra junto com Heart_ai. Desmarque PRV_DA_ai se não quiser recebê-lo neste protocolo.</p>
   <div class="prot-soma" id="prot_soma" role="group" aria-labelledby="prot_soma_t" hidden></div>
   <div class="est-rot" data-radai-frase>Estruturas disponíveis</div>
   <div class="prot-ferramentas">
    <input type="search" id="prot_filtro" class="est-filtro" spellcheck="false" autocomplete="off" placeholder="filtrar por nome ou task" aria-label="filtrar por nome ou task">
    <button type="button" id="prot_corpo_lote" class="bt sec" disabled><span data-radai-frase>Adicionar filtradas</span><b></b></button>
   </div>
   <div class="est-tabela-cx">
    <table class="est-tabela">
     <thead><tr><th scope="col" data-radai-frase>No STUDY</th><th scope="col" class="prot-col-unir" hidden data-radai-frase>Na união</th><th scope="col" data-radai-frase>Nome anatômico</th><th scope="col" data-radai-frase>Nome no STUDY</th><th scope="col" data-radai-frase>Task</th></tr></thead>
     <tbody id="prot_corpo"></tbody>
    </table>
   </div>
   <div class="est-erro" id="prot_e_estruturas"></div>
   <div class="est-rot prot-rot-unioes" data-radai-frase>Uniões</div>
   <div class="prot-unioes" id="prot_unioes"></div>
   <div class="linha" id="prot_uniao_abre"><button class="bt sec" type="button" id="prot_unir" data-radai-frase>Nova união</button></div>
   <div class="prot-uniao-form" id="prot_uniao_form" hidden>
    <input type="text" id="prot_uniao_nome" maxlength="16" spellcheck="false" autocomplete="off" placeholder="nome da união, até 16 caracteres" aria-label="nome da união, até 16 caracteres">
    <button class="bt sec" type="button" id="prot_uniao_criar" data-radai-frase>Criar a união com as marcadas</button>
    <button class="bt sec" type="button" id="prot_uniao_cancelar" data-radai-frase>Cancelar</button>
    <div class="est-erro" id="prot_e_uniao"></div>
   </div>
   <div class="est-rot prot-rot-unioes" data-radai-frase>Expansões, anéis e subtrações</div>
   <p class="prot-dica" data-radai-frase>Margem a partir de uma estrutura ou união deste protocolo: positiva expande, negativa contrai. O anel vai de uma distância a outra, medidas a partir da superfície.</p>
   <p class="prot-dica" data-radai-frase>A subtração tira de uma estrutura outra estrutura, com a margem que você der em volta dela.</p>
   <div class="prot-soma" id="prot_prontas" role="group" aria-labelledby="prot_prontas_t" hidden></div>
   <div class="prot-unioes" id="prot_derivadas"></div>
   <div class="linha"><button class="bt sec" type="button" id="prot_derivar" data-radai-frase>Nova expansão, anel ou subtração</button></div>
   <div class="est-rot prot-rot-unioes" data-radai-frase>Estruturas vazias</div>
   <p class="prot-dica" data-radai-frase>Vão ao TPS com nome e cor, sem contorno, para você desenhar lá.</p>
   <div class="prot-unioes" id="prot_vazias"></div>
   <div class="linha"><button class="bt sec" type="button" id="prot_vazia_nova" data-radai-frase>Nova estrutura vazia</button></div>
   <p class="prot-achado" id="prot_achado" hidden><span data-radai-frase>Este protocolo procura achado: no «Rodar agora», a confirmação aparece a cada execução.</span></p>
   <div class="linha prot-fim">
    <button class="prot-salvar" type="button" id="prot_salvar"><span class="prot-salvar-brilho" aria-hidden="true"></span><span class="prot-salvar-txt" data-radai-frase>Salvar protocolo</span></button>
    <button class="bt" type="button" id="prot_cancelar" data-radai-frase>Cancelar</button>
    <span class="msg est-msg" id="prot_msg" aria-live="polite"></span>
   </div>
  </div>
 </div>
</section>
"""

CSS = u"""
#ps_geral [hidden],#ps_estruturas [hidden]{display:none!important}
.est-bloco{margin-top:20px}
.est-rot{display:flex;align-items:center;gap:8px;font-size:11px;font-weight:700;
 letter-spacing:.4px;color:var(--accent);margin:0 0 5px}
.est-frase{margin:0 0 8px;font-size:12px;line-height:1.5;color:var(--text-muted);max-width:76ch}
.est-atual{margin:0 0 8px;font-size:12px;color:var(--text-muted)}
.est-atual code{font-family:var(--font-mono);overflow-wrap:anywhere;color:var(--text)}
.est-tag{display:inline-block;padding:1px 8px;border-radius:var(--r-pill);
 border:1px solid var(--line-strong);font:500 10.5px/1.5 var(--font-display);
 letter-spacing:0;color:var(--text-muted)}
.est-msg{display:block;min-height:18px;margin:6px 0 0;font-size:12.5px}
.est-msg.ok{color:var(--success)}
.est-msg.ruim{color:var(--perigo)}
.an-ops{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 0;max-width:760px}
.an-op,.en-op,.aj-op{flex:1 1 220px;text-align:start;padding:11px 13px;border-radius:var(--r-md);
 border:1px solid var(--line-strong);background:var(--panel-2);color:var(--text);
 font:inherit;cursor:pointer;transition:border-color .15s ease,box-shadow .15s ease}
.an-op b,.en-op b,.aj-op b{display:block;font-size:13.5px}
.an-op span,.en-op span,.aj-op span{display:block;font-size:11.5px;line-height:1.45;color:var(--text-muted);margin-top:2px}
.an-op:hover,.en-op:hover,.aj-op:hover{border-color:var(--accent-line)}
.an-op[aria-checked="true"],.en-op[aria-checked="true"],.aj-op[aria-checked="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.an-op:focus-visible,.en-op:focus-visible,.aj-op:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.est-barra{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin:4px 0 10px}
.est-barra .ui-seg{flex:0 0 auto}
#ps_estruturas input.est-filtro{flex:1 1 220px;width:auto;min-width:0;max-width:340px;
 font-family:var(--font-display);background:var(--bg-0);margin:0}
#ps_estruturas .prot-editor input.est-filtro{display:block;width:100%;margin:0 0 8px}
label.est-todas{display:flex;align-items:center;gap:8px;margin:0;font-size:12px;font-weight:400;
 letter-spacing:0;color:var(--text-muted);cursor:pointer}
label.est-todas input{width:16px;height:16px;margin:0;flex:0 0 auto}
.est-tabela-cx{max-height:460px;overflow:auto;border:1px solid var(--line,#243249);
 border-radius:var(--r-md,10px);background:var(--bg-0,#070f1d);scrollbar-gutter:stable}
.est-tabela-cx + .est-rot{margin-top:18px}
.est-tabela{width:100%;border-collapse:collapse;font-size:12.5px}
#ps_estruturas .prot-ferramentas{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:6px 0 9px}
#ps_estruturas .prot-ferramentas input.est-filtro{margin:0;max-width:none}
#ps_estruturas .prot-ferramentas button{margin:0;font-size:12px}
#ps_estruturas .est-ordenar{display:flex;align-items:center;justify-content:space-between;width:100%;gap:4px;
 font:inherit;letter-spacing:inherit;color:inherit;cursor:pointer;text-transform:inherit;padding:3px 0;background:none;border:none;margin:0}
#ps_estruturas .est-ordenar b{color:var(--accent,#51dece);font-size:14px}
#ps_estruturas input.est-col-filtro{display:block;min-width:65px;width:100%;height:27px;box-sizing:border-box;
 border:1px solid var(--line-strong,#354967);border-radius:5px;background:var(--bg-1,#0c1525);color:var(--text,#e7eef8);font:12px sans-serif;padding:2px 6px;margin:4px 0}
#ps_estruturas input.est-col-filtro::placeholder{color:var(--text-dim,#9baec6);opacity:1}
#ps_estruturas input.est-col-filtro:focus{outline:1px solid var(--accent,#43bdca)}
#ps_estruturas .prot-indisp .est-sub{color:var(--warn,#ffbd77);white-space:normal}
.est-tabela thead th{position:sticky;top:0;z-index:1;background:var(--panel,#101a2a);text-align:start;
 padding:8px 10px;font:600 11px/1.3 var(--font-display);letter-spacing:.3px;
 color:var(--text-dim);border-bottom:1px solid var(--line-strong);white-space:nowrap}
.est-tabela td{padding:6px 10px;border-bottom:1px solid var(--line,#1b283c);vertical-align:middle;
 color:var(--text);line-height:1.45}
.est-tabela tbody tr:hover td{background:var(--panel)}
.est-tabela tr.com-erro td{background:var(--fundo-perigo)}
.est-mono{font-family:var(--font-mono);font-size:12px;color:var(--text-muted);overflow-wrap:anywhere}
.est-mono span{color:var(--text)}
.est-sub{display:block;font-size:11px;color:var(--text-dim)}
.est-chip{display:inline-block;margin-inline-start:6px;padding:0 7px;border-radius:var(--r-pill);
 border:1px solid var(--line-strong);font:500 10px/1.6 var(--font-display);letter-spacing:.3px;
 color:var(--text-dim);white-space:nowrap;vertical-align:1px}
.est-chip.achado{border-color:var(--borda-aviso);color:var(--aviso)}
.est-cor{width:74px;text-align:center}.est-cor input[type=color]{width:42px;height:32px;padding:2px;border:1px solid var(--line);background:var(--panel-2);border-radius:var(--r-md);cursor:pointer}.est-cor input:disabled{opacity:.45;cursor:not-allowed}
.est-proprio{min-width:170px;width:30%}
.est-proprio input{margin:0;padding:6px 8px;font-size:12.5px;background:var(--panel-2);
 border-color:var(--line-strong)}
.est-proprio input:disabled{opacity:.45;cursor:not-allowed}
.est-proprio input[aria-invalid="true"]{border-color:var(--perigo)}
.est-erro{min-height:0;margin:3px 0 0;font-size:11.5px;line-height:1.4;color:var(--perigo)}
.est-erro:empty{margin:0}
.est-vazio{padding:16px 12px;color:var(--text-dim);font-size:12.5px}
.est-vazio-p{margin:0 0 8px;font-size:12.5px;color:var(--text-dim)}
.est-acoes{margin-top:10px;align-items:center}
.prot-lista{display:flex;flex-direction:column;gap:8px;margin:4px 0 8px;max-width:820px}
.prot-item{border:1px solid var(--line);border-radius:var(--r-md);background:var(--panel);
 transition:border-color 200ms ease,box-shadow 200ms ease}
.prot-item[open]{border-color:var(--line-strong)}
.prot-item-cab{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 12px;
 list-style:none;cursor:pointer;border-radius:inherit}
.prot-item-cab::-webkit-details-marker{display:none}
.prot-item-cab:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.prot-item-seta{flex:0 0 auto;color:var(--text-dim);font-size:11px;transition:transform 200ms cubic-bezier(.22,1,.36,1)}
.prot-item[open] .prot-item-seta{transform:rotate(90deg)}
.prot-item-acoes{display:flex;flex-wrap:wrap;gap:6px;margin-inline-start:auto}
.prot-item-corpo{padding:0 14px 12px 32px;font-size:12px;color:var(--text-muted)}
.prot-item-corpo dl{margin:0;display:grid;grid-template-columns:max-content 1fr;gap:4px 12px}
.prot-item-corpo dt{color:var(--text-dim);font-weight:600}
.prot-item-corpo dd{margin:0;font-family:var(--font-mono);overflow-wrap:anywhere;color:var(--text)}
.prot-item.prot-novo{animation:prot-entra 640ms cubic-bezier(.22,1,.36,1)}
@keyframes prot-entra{0%{opacity:0;transform:translateY(-6px) scale(.985);box-shadow:0 0 0 0 rgba(47,208,130,0)}
 45%{opacity:1;box-shadow:0 0 0 3px rgba(47,208,130,.45)}100%{transform:none;box-shadow:0 0 0 0 rgba(47,208,130,0)}}
.prot-item-txt{flex:1 1 260px;display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;min-width:0}
.prot-dica{margin:0 0 8px;font-size:12px;color:var(--text-dim);max-width:760px}
.prot-deriv select{flex:0 1 200px;width:auto;margin:0;padding:6px 8px;font-size:12.5px}
.prot-soma{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:0 0 12px;font-size:12px;color:var(--text-muted)}
.prot-soma>span{display:inline-flex;align-items:center;gap:5px}
.prot-soma button{margin:0;padding:5px 12px;border:1px solid var(--line-strong);border-radius:999px;background:transparent;color:var(--text);
 font:600 12px/1.25 var(--font-display);cursor:pointer}
.prot-soma button[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:#06121f}
.prot-soma button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.prot-soma button:disabled{opacity:.45;cursor:default}
.prot-tira{display:inline-flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:12px;color:var(--text-muted)}
.prot-deriv .prot-tira select{flex:0 0 110px;width:110px}
.prot-sai{margin:0;padding:4px 10px;border:1px solid var(--line-strong);border-radius:999px;background:transparent;color:var(--text);
 font:12px/1.4 var(--font-mono);cursor:pointer}
.prot-sai:hover{border-color:var(--accent-line)}
.prot-sai:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.prot-forma{display:inline-flex;border:1px solid var(--line-strong);border-radius:999px;overflow:hidden}
.prot-forma button{margin:0;padding:5px 12px;border:0;border-radius:0;background:transparent;color:var(--text-muted);
 font-size:12px;cursor:pointer;transition:background-color 160ms ease,color 160ms ease}
.prot-forma button[aria-checked=true]{background:var(--accent);color:#06121f}
.prot-mm{display:inline-flex;align-items:center;gap:6px;margin:0;font-size:12px;color:var(--text-muted)}
.prot-uniao .prot-mm input{flex:0 0 76px;width:76px;margin:0;padding:5px 6px;font-size:12.5px;text-align:end}
.prot-fim{align-items:center;gap:10px}
.prot-salvar{position:relative;overflow:hidden;isolation:isolate;display:inline-flex;align-items:center;gap:8px;
 min-height:40px;margin:0;padding:0 24px;border:1px solid rgba(124,240,180,.55);border-radius:999px;
 background:linear-gradient(135deg,#1f9d5f 0%,#2fd082 52%,#1b8f56 100%);color:#03170c;
 font:650 14px/1 var(--font-display);letter-spacing:.01em;cursor:pointer;
 box-shadow:0 8px 22px -10px rgba(47,208,130,.85),inset 0 1px 0 rgba(255,255,255,.4);
 transition:transform 160ms cubic-bezier(.22,1,.36,1),box-shadow 220ms ease,filter 220ms ease}
.prot-salvar:hover{filter:saturate(1.12) brightness(1.04);
 box-shadow:0 12px 28px -10px rgba(47,208,130,.95),inset 0 1px 0 rgba(255,255,255,.5)}
.prot-salvar:active{transform:scale(.97)}
.prot-salvar:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.prot-salvar:disabled{cursor:progress;filter:saturate(.6)}
.prot-salvar-txt{position:relative;z-index:1}
.prot-salvar-brilho{position:absolute;inset:-2px;z-index:0;pointer-events:none;
 background:linear-gradient(110deg,transparent 32%,rgba(255,255,255,.6) 48%,transparent 64%);
 transform:translateX(-130%);animation:prot-brilho 2800ms cubic-bezier(.4,0,.2,1) infinite}
@keyframes prot-brilho{0%,58%{transform:translateX(-130%)}100%{transform:translateX(130%)}}
.prot-salvar[data-ok=true]{animation:prot-pulso 640ms cubic-bezier(.22,1,.36,1)}
@keyframes prot-pulso{0%{box-shadow:0 0 0 0 rgba(47,208,130,.65)}100%{box-shadow:0 0 0 16px rgba(47,208,130,0)}}
@media (prefers-reduced-motion:reduce){.prot-salvar-brilho{display:none;animation:none}
 .prot-salvar,.prot-salvar[data-ok=true],.prot-item.prot-novo,.prot-item-seta{animation:none;transition:none}}
.prot-item-txt>b{font-size:13.5px;color:var(--text);overflow-wrap:anywhere}
.prot-item-n{flex:1 1 100%;font-size:11.5px;color:var(--text-muted)}
.prot-item .bt.sec{margin-top:0}
.est-cab{display:flex;align-items:center;gap:10px;margin:4px 0 10px;
 font:650 15.5px/1.3 var(--font-display);letter-spacing:.005em;color:var(--text)}
.est-cab::before{content:"";flex:none;width:4px;height:18px;border-radius:2px;background:var(--accent)}
.est-cab ~ .est-cab{margin-top:28px;padding-top:22px;border-top:1px solid var(--line)}
.prot-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));
 gap:12px;max-width:640px;margin:8px 0 4px}
.prot-card{display:flex;align-items:center;gap:12px;margin:0;padding:12px 14px;text-align:start;
 border:1px solid var(--line-strong);border-radius:var(--r-lg);background:var(--panel);color:var(--text);
 font:inherit;cursor:pointer;
 transition:border-color 160ms ease,background-color 160ms ease,box-shadow 200ms ease,transform 160ms cubic-bezier(.22,1,.36,1)}
.prot-card:hover{border-color:var(--accent)}
.prot-card:active{transform:scale(.985)}
.prot-card:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.prot-card.ativo{border-color:var(--accent);background:var(--accent-fraco);box-shadow:inset 0 0 0 1px var(--accent)}
.prot-card-ic{display:grid;place-items:center;flex:none;width:34px;height:34px;border-radius:10px;
 background:var(--accent-fraco);color:var(--accent);font-size:18px;transition:background-color 160ms ease,color 160ms ease}
.prot-card.ativo .prot-card-ic{background:var(--accent);color:var(--panel)}
.prot-card-txt{display:grid;gap:2px;min-width:0}
.prot-card-tit{font:600 13.5px/1.3 var(--font-display);color:var(--text)}
.prot-card-sub{font-size:11.5px;line-height:1.4;color:var(--text-muted)}
.prot-padrao,.prot-editor{animation:prot-abre 220ms cubic-bezier(.22,1,.36,1)}
@keyframes prot-abre{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
.prot-padrao{margin:12px 0 0;padding:12px 14px;border:1px solid var(--line-strong);border-radius:var(--r-lg);background:var(--panel)}
.prot-padrao-lista{display:grid;gap:6px;margin-top:6px}
.prot-padrao-item{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;padding:6px 8px;border-radius:var(--r-md);background:var(--bg-1);
 transition:background-color 160ms ease,box-shadow 160ms ease}
.prot-padrao-item.escolhido{background:var(--accent-fraco);box-shadow:inset 0 0 0 1px var(--accent)}
.prot-copia-grupo{margin:10px 2px 0;font-size:12px;font-weight:600;color:var(--text-muted)}
.prot-copia-grupo:first-child{margin-top:0}
@media (prefers-reduced-motion:reduce){.prot-padrao,.prot-editor,.prot-card{animation:none;transition:none}}
.prot-padrao-item .bt.sec{margin:0 0 0 auto}
.prot-item .bt.perigo{background:var(--fundo-perigo);color:var(--perigo)}
.prot-editor{margin:12px 0 0;padding:14px;border:1px solid var(--line-strong);
 border-radius:var(--r-lg);background:var(--panel)}
.prot-editor>.linha{margin-top:12px}
#ps_limpar .reg-resumo-tit{margin:18px 0 6px;font:600 12.5px/1.3 var(--font-display);
 color:var(--text)}
.prot-campos{display:flex;flex-wrap:wrap;gap:12px 18px;margin:0 0 12px}
.prot-campo{flex:1 1 260px;min-width:0}
.prot-campo:last-child{flex:0 0 auto}
.prot-rot-unioes{margin-top:14px}
.prot-unioes{display:flex;flex-direction:column;gap:8px;margin:0 0 6px}
.prot-uniao{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;padding:8px 10px;
 border:1px solid var(--line);border-radius:var(--r-md);background:var(--bg-1)}
.prot-uniao input{flex:0 0 190px;width:190px;margin:0;padding:6px 8px;font-size:12.5px}
.prot-uniao .bt.sec{margin-top:0}
.prot-partes{flex:1 1 240px;font:12px/1.5 var(--font-mono);color:var(--text-muted);overflow-wrap:anywhere}
.prot-uniao .est-erro{flex:1 1 100%}
.prot-uniao-form{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:6px 0 0}
.prot-uniao-form input{flex:0 0 240px;width:240px;margin:0}
.prot-uniao-form .bt.sec{margin-top:0}
.prot-uniao-form .est-erro{flex:1 1 100%}
.prot-achado{margin:10px 0 0;padding:8px 11px;border-radius:var(--r-md);
 border:1px solid var(--borda-aviso);background:var(--fundo-aviso);font-size:12.5px;color:var(--text)}
.exi-previa{margin:10px 0 0;padding:12px 14px;border:1px solid var(--line-strong);
 border-radius:var(--r-lg);background:var(--panel);max-width:900px}
.pers-escolha{display:flex;flex-wrap:wrap;gap:6px 18px;border:0;padding:0;margin:12px 0}
.pers-escolha legend{font-weight:600;margin-block-end:4px}
.pers-escolha label{display:inline-flex;align-items:center;gap:6px;color:var(--text);font-weight:400}
.pers-escolha input[type=radio]{width:16px;height:16px;margin:0}
#pers_listas ul{margin:4px 0 8px;padding-inline-start:20px;overflow-wrap:anywhere;max-height:12em;overflow:auto}
#pers_previa .cfg-sub{margin-block:0 8px}
.exi-secao{padding:8px 0 10px;border-bottom:1px solid var(--line)}
.exi-secao:last-of-type{border-bottom:0}
label.exi-marca{display:flex;align-items:center;gap:8px;margin:0 0 6px;font-size:13px;
 font-weight:600;letter-spacing:0;color:var(--text);cursor:pointer}
label.exi-marca input{width:16px;height:16px;margin:0;flex:0 0 auto}
.exi-tabela{border-collapse:collapse;font-size:12px;margin:4px 0 0}
.exi-tabela th{text-align:start;padding:3px 14px 3px 0;color:var(--text-dim);font-weight:500;white-space:nowrap}
.exi-tabela td{padding:3px 14px 3px 0;font-family:var(--font-mono);color:var(--text-muted);
 overflow-wrap:anywhere;vertical-align:top}
.exi-tabela td.exi-aviso{font-family:var(--font-display);color:var(--perigo)}
.exi-linha{margin:2px 0;font-size:12px;color:var(--text-muted)}
.exi-linha code{font-family:var(--font-mono);color:var(--text)}
.exi-linha.ruim{color:var(--perigo)}
@media (prefers-reduced-motion:reduce){.an-op{transition:none}}
"""

JS = r"""
<script>
(function(){
 function $(id){ return document.getElementById(id) }
 function esc(s){ return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
   .replace(/>/g, '&gt;').replace(/"/g, '&quot;') }
 function retraduzir(){ try{ if(window.radaiRetraduzir) window.radaiRetraduzir() }catch(e){} }
 function html(el, h){ if(!el) return; if(window.uiHTML) window.uiHTML(el, h); else el.innerHTML = h }
 function frase(t){ return '<span data-radai-frase>' + esc(t) + '</span>' }
 function texto(el, t, tom){
  if(!el) return;
  if(window.uiTexto) window.uiTexto(el, t || ''); else el.textContent = t || '';
  el.classList.remove('ok'); el.classList.remove('ruim');
  if(tom) el.classList.add(tom);
  retraduzir();
 }
 function pedir(url, corpo){
  var o = (corpo === undefined) ? {} : {method:'POST', headers:{'Content-Type':'application/json'},
                                       body: JSON.stringify(corpo)};
  return fetch(url, o).then(function(r){ return r.json() });
 }
 function idioma(){
  var l = document.documentElement.getAttribute('lang');
  if(l) return l;
  try{ return localStorage.getItem('radai_idioma') || 'pt-BR' }catch(e){ return 'pt-BR' }
 }
 function segDefinir(s, v){
  if(!s) return;
  s.value = v;
  var cx = s.previousElementSibling;
  if(cx && cx._uiPintar) cx._uiPintar();
 }
 function semAcento(s){
  s = String(s || '').toLowerCase();
  return s.normalize ? s.normalize('NFD').replace(/[̀-ͯ]/g, '') : s;
 }
 function copia(o){ var r = {}; Object.keys(o || {}).forEach(function(k){ r[k] = o[k] }); return r }

 var MOTIVO = {
  espaco: 'sem espaço no começo nem no fim',
  ascii: 'só letras sem acento, números e sinais do teclado (ASCII)',
  limite: 'até 16 caracteres',
  barra: 'sem contrabarra: o DICOM a usa como separador',
  reservado: 'nome reservado a alvo (GTV, CTV, ITV, PTV) ou ao contorno externo (BODY, External)',
  repetido: 'repete o nome de outra estrutura',
  curta: 'uma união precisa de pelo menos duas estruturas',
  semNome: 'dê um nome à união'
 };
 function motivoDoNome(v){
  if(!v) return '';
  if(v !== v.trim()) return MOTIVO.espaco;
  if(/[^\x20-\x7e]/.test(v)) return MOTIVO.ascii;
  if(v.length > 16) return MOTIVO.limite;
  if(v.indexOf('\\') >= 0) return MOTIVO.barra;
  var a = v.toUpperCase();
  if(a === 'BODY' || a === 'EXTERNAL' || /^(GTV|CTV|ITV|PTV)/.test(a)) return MOTIVO.reservado;
  return '';
 }

 var ANEL = '', anelEditado=false;
 function anelPintar(v){
  ANEL = v;
  Array.prototype.forEach.call(document.querySelectorAll('.an-op'), function(b){
   var on = b.getAttribute('data-tps') === v;
   b.setAttribute('aria-checked', on ? 'true' : 'false');
   b.tabIndex = on ? 0 : -1;
  });
 }
 function anelEscolher(v){
  if(v && v!==ANEL){anelPintar(v); anelEditado=true}
 }
 Array.prototype.forEach.call(document.querySelectorAll('.an-op'), function(b){
  b.addEventListener('click', function(){ anelEscolher(b.getAttribute('data-tps')) });
  b.addEventListener('keydown', function(e){
   if(['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].indexOf(e.key) < 0) return;
   e.preventDefault();
   var ops = Array.prototype.slice.call(document.querySelectorAll('.an-op'));
   var i = ops.indexOf(b), n = ops.length;
   var k = (e.key === 'ArrowRight' || e.key === 'ArrowDown') ? (i + 1) % n : (i - 1 + n) % n;
   ops[k].focus(); anelEscolher(ops[k].getAttribute('data-tps'));
  });
 });

 function envioPintar(v){
  Array.prototype.forEach.call(document.querySelectorAll('.en-op'), function(b){
   var on = b.getAttribute('data-envio') === v;
   b.setAttribute('aria-checked', on ? 'true' : 'false');
   b.tabIndex = on ? 0 : -1;
  });
 }
 function envioGravar(v){
  envioPintar(v);
  fetch('/api/config/envio', {method: 'POST', headers: {'Content-Type': 'application/json'},
                              body: JSON.stringify({envio: v === '1'})})
   .then(function(r){ return r.json() }).then(function(d){
    var m = $('en_msg'); if(!m) return;
    m.className = 'msg est-msg ' + (d && d.ok ? 'ok' : 'ruim');
    m.textContent = frase(d && d.ok ? (d.envio ? 'Conexões externas permitidas.' : 'Conexões externas desligadas.')
                                    : 'Não consegui gravar.');
    if(d && d.ok){ envioPintar(d.envio ? '1' : '0'); estacao(); }
    retraduzir();
   }).catch(function(){});
 }
 Array.prototype.forEach.call(document.querySelectorAll('.en-op'), function(b){
  b.addEventListener('click', function(){ envioGravar(b.getAttribute('data-envio')) });
  b.addEventListener('keydown', function(e){
   if(['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].indexOf(e.key) < 0) return;
   e.preventDefault();
   var ops = Array.prototype.slice.call(document.querySelectorAll('.en-op'));
   var k = (ops.indexOf(b) + 1) % ops.length;
   ops[k].focus(); envioGravar(ops[k].getAttribute('data-envio'));
  });
 });

 var EST = {mod: 'CT', cache: {}, modo: 'padrao', salvo: {modo: 'padrao', nomes: {}, cores: {}},
            nomes: {}, cores: {}, erros: {}, todas: false, carregado: false};
 var PROT = {lista: [], ed: null, unindo: false, marcadas: {}, armado: '', aberto: {}, novo: '', salvando: false, modo: '', escolhido: ''};

 function resumo(){
  var modo = EST.salvo.modo, n = PROT.lista.length;
  var h = frase(modo === 'proprios' ? 'Tags próprias' : 'Padrão') + ' &middot; <b>' + n + '</b> '
        + frase('protocolo(s) próprio(s)');
  html($('cst_estruturas'), h);
  html($('sub_estruturas'), '&#8212; ' + h);
  retraduzir();
 }

 function estacao(){
  pedir('/api/config/estacao').then(function(d){
   anelPintar(d.tps_em_vigor || 'eclipse');
   envioPintar(d.envio === true ? '1' : '0');
   var fav = d.favorita || '';
   if($('fav_atual')) $('fav_atual').hidden = !fav;
   if($('fav_caminho')) $('fav_caminho').textContent = fav;
   if(!EST.carregado){ EST.salvo.modo = d.modo || 'padrao'; EST.modo = EST.salvo.modo }
   resumo();
  }).catch(function(){});
 }

 function corHex(c){ return '#' + (c || [160,160,160]).map(function(v){ return ('0' + Math.max(0,Math.min(255,+v || 0)).toString(16)).slice(-2) }).join('') }
 function estCarregar(mod, depois){
  if(EST.cache[mod]){ if(depois) depois(EST.cache[mod]); return }
  pedir('/api/config/estruturas?modalidade=' + encodeURIComponent(mod)
        + '&idioma=' + encodeURIComponent(idioma())).then(function(d){
   EST.cache[mod] = d || {linhas: []};
   if(!EST.carregado){
    EST.carregado = true;
    EST.modo = d.modo || 'padrao';
    EST.salvo = {modo: EST.modo, nomes: copia(d.nomes), cores: copia(d.cores)};
    EST.nomes = copia(d.nomes); EST.cores = copia(d.cores);
    segDefinir($('est_modo'), EST.modo);
   }
   if(depois) depois(EST.cache[mod]);
  }).catch(function(){
   EST.cache[mod] = null;
   if(depois) depois({linhas: [], erro: 'Não consegui ler a lista de estruturas.'});
  });
 }

 function linhas(mod){
  var d = EST.cache[mod] || {linhas: []}, vistos = {}, saida = [];
  (d.linhas || []).forEach(function(l){
   if(vistos[l.nome_padrao]) return;
   vistos[l.nome_padrao] = 1;
   saida.push(l);
  });
  return saida;
 }
 function visivel(l, filtro, todas){
  if(!todas && !l.no_study) return false;
  if(!filtro) return true;
  var t = semAcento(filtro);
  return [l.nome_padrao, l.anatomico, l.task, l.fonte, EST.nomes[l.nome_padrao] || ''].some(function(x){
   return semAcento(x).indexOf(t) >= 0 });
 }

 var CHIP_OPCIONAL = '<span class="est-chip" data-radai-frase>Opcional</span>';
 function fonteDaLinha(l){ return l.fonte ? '<span class="est-sub">' + esc(l.fonte) + '</span>' : '' }

 var ORDENS = {};
 function combinaTexto(valor, busca){
  var texto = semAcento(String(valor || ''));
  return semAcento(String(busca || '')).trim().split(/\s+/).every(function(t){return texto.includes(t)});
 }
 function combinaColunas(id, valores){
  var f = ORDENS[id].filtros;
  return Object.keys(f).every(function(k){return combinaTexto(valores[k], f[k])});
 }
 function ordenarColunas(id, a){
  var o = ORDENS[id];
  if(o.coluna) a.sort(function(x,y){
   return o.sentido * String(x.valores[o.coluna] || '').localeCompare(String(y.valores[o.coluna] || ''),undefined,{sensitivity:'base',numeric:true});
  });
 }
 function prepararColunas(id, campos, pintar){
  var o = ORDENS[id] = {coluna:'', sentido:1, filtros:{}};
  var headers = $(id).closest('table').querySelectorAll('thead th');
  campos.forEach(function(k,i){
   if(!k) return;
   var th=headers[i], rot = th.textContent;
   th.removeAttribute('data-radai-frase');
   th.innerHTML='<button type="button" class="est-ordenar">'+frase(rot)+'<b aria-hidden="true">↕</b></button>'
     + '<input class="est-col-filtro" type="search" autocomplete="off" placeholder="Filtrar" aria-label="'+esc(rot)+'">';
   th.setAttribute('aria-sort','none');
   th.querySelector('button').onclick=function(){
    o.sentido = o.coluna === k ? -o.sentido : 1;
    o.coluna = k;
    headers.forEach(function(h){if(h.querySelector('.est-ordenar')){
      h.setAttribute('aria-sort',h===th ? (o.sentido>0?'ascending':'descending') : 'none');
      h.querySelector('b').textContent = h===th ? (o.sentido>0?'↑':'↓') : '↕';
    }});
    pintar();
   };
   th.querySelector('input').oninput=function(){ o.filtros[k]=this.value; pintar() };
  });
  if(id==='est_corpo') return;
  var b = $(id+'_lote');
  b.onclick = function(){
   if(!PROT.ed || b.disabled) return;
   b.nomes.forEach(function(n){protMudar(n,id==='prot_corpo')});
   protPintar();
  };
 }
 prepararColunas('est_corpo',['task','anatomico','nome','tag'],estPintar);
 prepararColunas('prot_selecionadas',[null,null,'anatomico','nome','task'],protPintar);
 prepararColunas('prot_corpo',[null,null,'anatomico','nome','task'],protPintar);
 function estConferir(){
  var erros = {}, grupos = {};
  Object.keys(EST.nomes).forEach(function(n){
   var m = motivoDoNome(EST.nomes[n]); if(m) erros[n] = m });
  linhas(EST.mod).forEach(function(l){
   var e = (EST.nomes[l.nome_padrao] || l.nome_padrao).toLowerCase();
   (grupos[e] = grupos[e] || []).push(l.nome_padrao);
  });
  Object.keys(grupos).forEach(function(k){
   if(grupos[k].length < 2) return;
   grupos[k].forEach(function(n){ if(EST.nomes[n] && !erros[n]) erros[n] = MOTIVO.repetido });
  });
  EST.erros = erros;
  Array.prototype.forEach.call($('est_corpo').querySelectorAll('input[data-n]'), function(i){
   var m = erros[i.getAttribute('data-n')] || '', tr = i.closest('tr');
   if(m) i.setAttribute('aria-invalid', 'true'); else i.removeAttribute('aria-invalid');
   if(tr) tr.classList.toggle('com-erro', !!m);
   html(i.nextElementSibling, m ? frase(m) : '');
  });
  retraduzir();
  return erros;
 }

 function estPintar(){
  var d = EST.cache[EST.mod] || {linhas: []}, ls = linhas(EST.mod);
  var corpo = $('est_corpo'), propria = (EST.modo === 'proprios');
  $('est_cx').setAttribute('aria-busy', 'false');
  if(!ls.length){
   corpo.innerHTML = '<tr><td colspan="5" class="est-vazio">' + frase(d.erro || 'Nenhuma estrutura nesta modalidade.') + '</td></tr>';
   texto($('est_nota'), '');
   retraduzir();
   return;
  }
  var filtro = $('est_filtro').value, h = '', n = 0;
  var itens=ls.map(function(l,i){return {l:l,i:i,valores:{task:l.task,anatomico:l.anatomico,nome:l.nome_padrao,tag:EST.nomes[l.nome_padrao] || ''}}});
  ordenarColunas('est_corpo',itens);
  itens.forEach(function(item){
   var l=item.l, i=item.i;
   if(!visivel(l, filtro, EST.todas) || !combinaColunas('est_corpo',item.valores)) return;
   n++;
   var v = EST.nomes[l.nome_padrao] || '', err = EST.erros[l.nome_padrao] || '';
   h += '<tr' + (err ? ' class="com-erro"' : '') + '>'
     + '<td class="est-mono" data-radai-t="1" translate="no">' + esc(l.task) + fonteDaLinha(l) + '</td>'
     + '<td><span data-radai-t="1">' + esc(l.anatomico || '—') + '</span>'
     + (l.achado ? '<span class="est-chip achado" data-radai-frase>ACHADO</span>' : '') + '</td>'
     + '<td class="est-mono"><span id="est_n_' + i + '" data-radai-t="1" translate="no">' + esc(l.nome_padrao) + '</span>'
     + (l.no_study && !l.opcional ? '' : CHIP_OPCIONAL) + '</td>'
     + '<td class="est-proprio"><input type="text" maxlength="16" spellcheck="false" autocomplete="off" data-n="'
     + esc(l.nome_padrao) + '" value="' + esc(v) + '" aria-labelledby="est_h_proprio est_n_' + i + '"'
     + (propria ? '' : ' disabled') + (err ? ' aria-invalid="true"' : '') + '><div class="est-erro">'
     + (err ? frase(err) : '') + '</div></td>'
     + '<td class="est-cor"><input type="color" data-cor="' + esc(l.nome_padrao)
     + '" value="' + corHex(EST.cores[l.nome_padrao] || l.cor_padrao)
     + '" aria-labelledby="est_h_cor est_n_' + i + '"' + (propria && !l.achado ? '' : ' disabled') + '></td></tr>';
  });
  if(!n) h = '<tr><td colspan="5" class="est-vazio">' + frase('Nenhuma estrutura com este filtro.') + '</td></tr>';
  corpo.innerHTML = h;
  texto($('est_nota'), propria
   ? 'Com tags próprias, o STUDY sai com o nome que você escreveu; a linha em branco fica com o nome padrão.'
   : 'Em Padrão, o STUDY sai com os nomes padrão; o que você escreveu fica guardado.');
  retraduzir();
 }

 var tFiltro = null;
 $('est_filtro').addEventListener('input', function(){
  if(tFiltro) clearTimeout(tFiltro);
  tFiltro = setTimeout(estPintar, 160);
 });
 $('est_todas').addEventListener('change', function(){ EST.todas = this.checked; estPintar() });
 $('est_modal').addEventListener('change', function(){
  EST.mod = this.value;
  $('est_cx').setAttribute('aria-busy', 'true');
  estCarregar(EST.mod, function(){ estConferir(); estPintar() });
 });
 var tConf = null;
 $('est_corpo').addEventListener('input', function(ev){
   var i = ev.target, cor = i && i.getAttribute ? i.getAttribute('data-cor') : '';
   if(cor){
    var hex = i.value.replace('#', '');
    EST.cores[cor] = [0,2,4].map(function(k){ return parseInt(hex.slice(k,k+2),16) });
    return;
   }
   var n = i && i.getAttribute ? i.getAttribute('data-n') : '';
   if(!n) return;
  if(i.value) EST.nomes[n] = i.value; else delete EST.nomes[n];
  if(tConf) clearTimeout(tConf);
  tConf = setTimeout(estConferir, 140);
 });
 $('est_modo').addEventListener('change', function(){
  EST.modo = this.value; estPintar(); resumo();
 });
 function protCarregar(){
  pedir('/api/config/protocolos').then(function(d){
   PROT.lista = (d && d.protocolos) || [];
   protListar(); protPadraoListar(); resumo();
  }).catch(function(){});
 }
 function protResumoDerivada(d){
  if(d.forma === 'menos') return d.origem + ' \u2212 (' + (d.menos || []).join(' + ') + (d.mm ? ', +' + d.mm + ' mm' : '') + ')';
  if(d.forma === 'anel') return d.origem + ', ' + (d.de_mm > 0 ? '+' : '') + d.de_mm + ' \u2192 ' + (d.ate_mm > 0 ? '+' : '') + d.ate_mm + ' mm';
  return d.origem + ', ' + (d.mm > 0 ? '+' : '') + d.mm + ' mm';
 }
 function protDetalhes(p){
  var linhas = [['Estruturas', (p.estruturas || []).join(', ')],
                ['Uniões', (p.merges || []).map(function(m){ return m.nome + ' = ' + m.de.join(' + ') }).join('; ')],
                ['Expansões, anéis e subtrações', (p.derivadas || []).map(function(d){ return d.nome + ' = ' + protResumoDerivada(d) }).join('; ')],
                ['Estruturas vazias', (p.vazias || []).join(', ')]];
  return '<dl>' + linhas.filter(function(l){ return l[1] }).map(function(l){
   return '<dt data-radai-frase>' + esc(l[0]) + '</dt><dd data-radai-t="1" translate="no">' + esc(l[1]) + '</dd>' }).join('') + '</dl>';
 }
 function protListar(){
  var h = '';
  PROT.lista.forEach(function(p){
   var armado = PROT.armado === p.id;
   h += '<details class="prot-item' + (PROT.novo === p.id ? ' prot-novo' : '') + '" data-id="' + esc(p.id) + '"'
     + (PROT.aberto[p.id] ? ' open' : '') + '><summary class="prot-item-cab">'
     + '<span class="prot-item-seta" aria-hidden="true">&#9656;</span><span class="prot-item-txt">'
     + '<b data-radai-t="1">' + esc(p.nome) + '</b>'
     + '<span class="est-chip" data-radai-frase>' + (p.modalidade === 'MR' ? 'RM' : 'TC') + '</span>'
     + (p.tem_achado ? '<span class="est-chip achado" data-radai-frase>ACHADO</span>' : '')
     + '<span class="prot-item-n"><b>' + (p.estruturas || []).length + '</b> ' + frase('estrutura(s)')
     + ' &middot; <b>' + (p.merges || []).length + '</b> ' + frase('união(ões)')
     + ((p.derivadas || []).length ? ' &middot; <b>' + p.derivadas.length + '</b> ' + frase('expansão(ões), anel(éis) ou subtração(ões)') : '')
     + ((p.vazias || []).length ? ' &middot; <b>' + p.vazias.length + '</b> ' + frase('estrutura(s) vazia(s)') : '')
     + '</span></span><span class="prot-item-acoes">'
     + '<button class="bt sec" type="button" data-acao="editar" data-radai-frase>Editar</button>'
     + '<button class="bt sec" type="button" data-acao="duplicar" data-radai-frase>Duplicar</button>'
     + '<button class="bt sec' + (armado ? ' perigo' : '') + '" type="button" data-acao="apagar" data-radai-frase>'
     + (armado ? 'Confirmar: apagar' : 'Apagar') + '</button></span></summary>'
     + '<div class="prot-item-corpo">' + protDetalhes(p) + '</div></details>';
  });
  if(!h) h = '<p class="est-vazio-p">' + frase('Nenhum protocolo próprio. Sem protocolo, nada muda no «Rodar agora».') + '</p>';
  html($('prot_lista'), h);
  if(PROT.novo){ var n = PROT.novo; PROT.novo = ''; setTimeout(function(){
   var c = document.querySelector('.prot-item[data-id="' + n + '"]');
   if(c){ c.classList.remove('prot-novo'); } }, 700); }
  retraduzir();
 }
 function protNomeLivre(p){
  var usados = {};
  PROT.lista.forEach(function(x){ if(x.modalidade === p.modalidade) usados[String(x.nome).toLowerCase()] = 1 });
  var base = String(p.nome).replace(/ \(\d+\)$/, ''), n = 2, nome = '';
  do { var suf = ' (' + n + ')'; nome = base.slice(0, 60 - suf.length) + suf; n++ } while(usados[nome.toLowerCase()]);
  return nome;
 }
 function protPadraoCarregar(){
  pedir('/api/config/protocolos/padrao').then(function(d){
   PROT.padrao = (d && d.protocolos) || []; protPadraoListar();
  }).catch(function(){});
 }
 function protCopiaItem(p, chave, proprio){
  var n = '<b>' + (p.estruturas || []).length + '</b> ' + frase('estrutura(s)');
  if((p.merges || []).length) n += ' &middot; <b>' + p.merges.length + '</b> ' + frase('união(ões)');
  if((p.derivadas || []).length) n += ' &middot; <b>' + p.derivadas.length + '</b> ' + frase('expansão(ões), anel(éis) ou subtração(ões)');
  if((p.vazias || []).length) n += ' &middot; <b>' + p.vazias.length + '</b> ' + frase('estrutura(s) vazia(s)');
  return '<div class="prot-padrao-item" data-copia="' + esc(chave) + '"><span class="prot-item-txt">'
    + (proprio ? '<b data-radai-t="1">' : '<b data-radai-frase>') + esc(p.nome) + '</b>'
    + '<span class="est-chip" data-radai-frase>' + (p.modalidade === 'MR' ? 'RM' : 'TC') + '</span>'
    + (p.exemplo ? '<span class="est-chip" data-radai-frase>Exemplo</span>' : '')
    + '<span class="prot-item-n">' + n + '</span></span>'
    + '<button class="bt sec" type="button" data-copiar="' + esc(chave) + '" data-radai-frase>Duplicar</button></div>';
 }
 function protPadraoListar(){
  var proprios = '', padrao = '';
  PROT.lista.forEach(function(p){ proprios += protCopiaItem(p, 'proprio:' + p.id, true) });
  (PROT.padrao || []).forEach(function(p, i){ padrao += protCopiaItem(p, 'padrao:' + i, false) });
  var h = (proprios ? '<div class="prot-copia-grupo" data-radai-frase>Seus protocolos</div>' + proprios : '')
        + (padrao ? '<div class="prot-copia-grupo" data-radai-frase>Protocolos da suíte</div>' + padrao : '');
  html($('prot_padrao_lista'), h);
  $('prot_dup').hidden = !h;
  if(!h && PROT.modo === 'duplicar') protModo('');
  protEscolhido(PROT.modo === 'duplicar' ? PROT.escolhido : '');
  retraduzir();
 }
 // Os dois cards dividem a área de baixo: só um fica aberto por vez.
 function protModo(m){
  PROT.modo = m;
  [['novo', $('prot_novo')], ['duplicar', $('prot_dup')]].forEach(function(par){
   par[1].classList.toggle('ativo', par[0] === m);
   par[1].setAttribute('aria-expanded', par[0] === m ? 'true' : 'false');
  });
  $('prot_padrao').hidden = m !== 'duplicar';
  if(m !== 'duplicar') protEscolhido('');
 }
 function protEscolhido(chave){
  PROT.escolhido = chave || '';
  Array.prototype.forEach.call(document.querySelectorAll('#prot_padrao_lista .prot-padrao-item'), function(el){
   el.classList.toggle('escolhido', !!chave && el.getAttribute('data-copia') === chave) });
 }
 function protRecolher(){ PROT.ed = null; $('prot_editor').hidden = true }
 $('prot_padrao_lista').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-copiar]') : null;
  if(!b) return;
  var chave = b.getAttribute('data-copiar'), k = chave.indexOf(':'), tipo = chave.slice(0, k), ref = chave.slice(k + 1);
  var p = tipo === 'proprio' ? PROT.lista.filter(function(x){ return x.id === ref })[0] : (PROT.padrao || [])[+ref];
  if(!p) return;
  PROT.armado = '';
  protEscolhido(chave);
  // GUARDA: a cópia de um protocolo próprio leva tudo dele (uniões, expansões, anéis, vazias, DA com coração); só o id e o nome mudam.
  var c = tipo === 'proprio' ? JSON.parse(JSON.stringify(p))
        : JSON.parse(JSON.stringify({modalidade: p.modalidade, estruturas: p.estruturas, merges: p.merges || [], derivadas: p.derivadas || [], vazias: []}));
  var titulo = b.closest('[data-copia]').querySelector('.prot-item-txt > b');
  var nomeBase = tipo === 'proprio' || !titulo ? p.nome : titulo.textContent.trim();
  if(tipo !== 'proprio') c.da_com_coracao = c.estruturas.includes('PRV_DA_ai');
  var ocupado = PROT.lista.some(function(x){return x.modalidade === p.modalidade && x.nome.toLowerCase() === nomeBase.toLowerCase()});
  c.id = ''; c.nome = p.exemplo && !ocupado ? nomeBase : protNomeLivre({nome: nomeBase, modalidade: p.modalidade});
  protAbrir(c);
  texto($('prot_msg'), tipo === 'proprio' ? 'Cópia do seu protocolo. Ajuste o que quiser e salve.'
                                         : 'Cópia do protocolo padrão. Ajuste o que quiser e salve.', 'ok');
 });
 function protDuplicar(p){
  var c = JSON.parse(JSON.stringify(p));
  c.id = ''; c.nome = protNomeLivre(p);
  pedir('/api/config/protocolos', {protocolo: c}).then(function(d){
   if(d && d.ok){ PROT.novo = (d.protocolo || {}).id || ''; texto($('prot_lista_msg'), 'Protocolo duplicado.', 'ok'); protCarregar(); return }
   texto($('prot_lista_msg'), (d && d.erro) || 'Não consegui duplicar.', 'ruim');
  }).catch(function(){ texto($('prot_lista_msg'), 'Não consegui duplicar.', 'ruim') });
 }
 $('prot_lista').addEventListener('toggle', function(ev){
  var d = ev.target;
  if(d && d.classList && d.classList.contains('prot-item')) PROT.aberto[d.getAttribute('data-id')] = d.open;
 }, true);
 $('prot_lista').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-acao]') : null;
  if(!b) return;
  ev.preventDefault();
  var item = b.closest('.prot-item'), id = item ? item.getAttribute('data-id') : '';
  var p = PROT.lista.filter(function(x){ return x.id === id })[0];
  if(!p) return;
  if(b.getAttribute('data-acao') === 'editar'){ PROT.armado = ''; protModo(''); protAbrir(p); return }
  if(b.getAttribute('data-acao') === 'duplicar'){ PROT.armado = ''; protDuplicar(p); return }
  if(PROT.armado === id) return protApagar(id);
  // GUARDA: sem as falas do ajudante, o segundo clique no próprio botão é a confirmação.
  function armar(){ PROT.armado = id; protListar() }
  if(!window.radaiFala) return armar();
  window.radaiFala.pedir('config.apagar_protocolo', {nome: p.nome})
   .then(function(v){ if(v === 'apagar') protApagar(id) }, armar);
 });
 function protApagar(id){
  PROT.armado = '';
  pedir('/api/config/protocolos/apagar', {id: id}).then(function(d){
   if(d && d.ok){ texto($('prot_lista_msg'), 'Protocolo apagado.', 'ok'); protCarregar(); return }
   texto($('prot_lista_msg'), (d && d.erro) || 'Não consegui apagar.', 'ruim'); protListar();
  }).catch(function(){ texto($('prot_lista_msg'), 'Não consegui apagar.', 'ruim') });
 }

 function protErros(erros){
  ['nome', 'modalidade', 'estruturas'].forEach(function(k){
   html($('prot_e_' + k), erros[k] ? frase(erros[k]) : '') });
  (PROT.ed ? PROT.ed.merges : []).forEach(function(m, i){
   html($('prot_e_uniao_' + i), erros['uniao:' + i] ? frase(erros['uniao:' + i]) : '') });
  (PROT.ed ? PROT.ed.derivadas || [] : []).forEach(function(m, i){
   html($('prot_e_derivada_' + i), erros['derivada:' + i] ? frase(erros['derivada:' + i]) : '') });
  (PROT.ed ? PROT.ed.vazias || [] : []).forEach(function(m, i){
   html($('prot_e_vazia_' + i), erros['vazia:' + i] ? frase(erros['vazia:' + i]) : '') });
  retraduzir();
 }
 function protAchado(){
  var marcadas = {};
  PROT.ed.estruturas.forEach(function(n){ marcadas[n] = 1 });
  PROT.ed.merges.forEach(function(m){ m.de.forEach(function(n){ marcadas[n] = 1 }) });
  var tem = linhas(PROT.ed.modalidade).some(function(l){ return l.achado && marcadas[l.nome_padrao] });
  $('prot_achado').hidden = !tem;
 }
 function protUnioes(){
  var h = '';
  PROT.ed.merges.forEach(function(m, i){
   h += '<div class="prot-uniao"><input type="text" maxlength="16" spellcheck="false" autocomplete="off" data-uniao="'
     + i + '" value="' + esc(m.nome) + '" aria-label="nome da união, até 16 caracteres">'
     + '<span class="prot-partes" data-radai-t="1" translate="no">' + m.de.map(esc).join(' + ') + '</span>'
     + '<button class="bt sec" type="button" data-desfazer="' + i + '" data-radai-frase>Desfazer</button>'
     + '<div class="est-erro" id="prot_e_uniao_' + i + '"></div></div>';
  });
  if(!h) h = '<p class="est-vazio-p">' + frase('Nenhuma união.') + '</p>';
  html($('prot_unioes'), h);
 }
 function protOrigens(){
  var tags = (EST.salvo.modo === 'proprios') ? EST.salvo.nomes : {}, saida = [];
  PROT.ed.merges.forEach(function(m){ if(m.nome) saida.push({v: m.nome, rot: m.nome + ' (' + m.de.length + ')', uniao: true}) });
  PROT.ed.estruturas.forEach(function(n){ if(n.indexOf('ACHADO:')!==0) saida.push({v:n,rot:tags[n]||n}) });
  if((PROT.ed.derivadas||[]).some(function(d){return d.origem==='LNL_UNION_ai'}))
   saida.push({v:'LNL_UNION_ai', rot:'Soma interna dos níveis cervicais'});
  return saida;
 }
 function protNumero(v){ return (v === null || v === undefined || v === '') ? '' : String(v) }
 function protOQueSai(d, i, origens){
  var tira = d.menos || [], livres = origens.filter(function(o){ return !tira.includes(o.v) && o.v !== d.origem });
  function rotulo(v){ var o = origens.filter(function(x){ return x.v === v })[0]; return o ? o.rot : v }
  return '<span class="prot-tira"><span data-radai-frase>Tirar</span>'
   + tira.map(function(v, k){
      return '<button type="button" class="prot-sai" data-dsai="' + i + '" data-k="' + k + '" title="Remover" aria-label="' + esc((window.radaiFrase ? window.radaiFrase('Remover') : 'Remover') + ' ' + rotulo(v)) + '">'
       + '<span data-radai-t="1" translate="no">' + esc(rotulo(v)) + '</span> &#215;</button>' }).join('')
   + (livres.length || !tira.length ? '<select data-dtirar="' + i + '" aria-label="Tirar"><option value="" selected data-radai-frase>escolha</option>'
      + livres.map(function(o){ return '<option value="' + esc(o.v) + '" data-radai-t="1">' + esc(o.rot) + '</option>' }).join('') + '</select>' : '')
   + '</span>';
 }
 // Margens do encéfalo já montadas. A medida e o nome continuam editáveis na linha de cada uma.
 var HIPOCAMPOS = {nome: 'Hippocampi_ai', de: ['Hippocampus_L_ai', 'Hippocampus_R_ai']};
 var PRONTAS = [
  {rot: 'Hipocampos com 5 mm', uniao: HIPOCAMPOS, d: {nome: 'Hippo_5mm_ai', forma: 'solida', mm: 5}},
  {rot: 'Encéfalo menos hipocampos com 5 mm', estrutura: 'Brain_ai', tira: HIPOCAMPOS, d: {nome: 'Brain-Hippo5_ai', forma: 'menos', mm: 5}},
  {rot: 'Tronco encefálico com 3 mm', estrutura: 'Brainstem_ai', d: {nome: 'BrainSt_3mm_ai', forma: 'solida', mm: 3}},
  {rot: 'Quiasma óptico com 3 mm', uniao: {nome: 'Chiasm_ai', de: ['CChiasm_L_ai', 'CChiasm_R_ai']}, d: {nome: 'Chiasm_3mm_ai', forma: 'solida', mm: 3}}
 ];
 function protPecas(x){ return [].concat(x.estrutura || [], (x.uniao || {}).de || [], (x.tira || {}).de || []) }
 function protProntas(){
  var cx = $('prot_prontas'), livre = {};
  linhas(PROT.ed.modalidade).forEach(function(l){ if(!l.bloqueio) livre[l.nome_padrao] = 1 });
  cx.hidden = PROT.ed.modalidade !== 'MR';
  html(cx, cx.hidden ? '' : '<b id="prot_prontas_t" data-radai-frase>Margens do encéfalo</b>' + PRONTAS.map(function(x, i){
   var ja = PROT.ed.derivadas.some(function(d){ return d.nome === x.d.nome });
   return '<button type="button" data-pronta="' + i + '" aria-pressed="' + ja + '"' + (protPecas(x).every(function(n){ return livre[n] }) ? '' : ' disabled') + ' data-radai-frase>' + x.rot + '</button>'
  }).join('') + (PRONTAS.every(function(x){ return protPecas(x).every(function(n){ return livre[n] }) }) ? ''
    : '<span data-radai-frase>Requer o patch NEURO RT com os recursos dele. Configurações → 8 · Plugins e Patchs.</span>'));
 }
 $('prot_prontas').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-pronta]') : null;
  if(!b || !PROT.ed) return;
  var x = PRONTAS[+b.getAttribute('data-pronta')], ds = PROT.ed.derivadas;
  function unir(u){
   var igual = PROT.ed.merges.filter(function(m){ return m.de.slice().sort().join() === u.de.slice().sort().join() })[0];
   if(!igual) PROT.ed.merges.push(igual = {nome: u.nome, de: u.de.slice()});
   return igual.nome;
  }
  var ja = ds.findIndex(function(d){ return d.nome === x.d.nome });
  if(ja >= 0) ds.splice(ja, 1);
  else {
   if(x.estrutura) protMudar(x.estrutura, true);
   var d = Object.assign({}, x.d, {origem: x.estrutura || unir(x.uniao)});
   if(x.tira) d.menos = [unir(x.tira)];
   ds.push(d);
  }
  protPintar();
  var volta = document.querySelector('[data-pronta="' + b.getAttribute('data-pronta') + '"]');
  if(volta) volta.focus({preventScroll: true});
 });
 function protDerivadas(){
  var origens = protOrigens(), h = '';
  (PROT.ed.derivadas || []).forEach(function(d, i){
   var anel = d.forma === 'anel', menos = d.forma === 'menos', achou = false, ops = '';
   origens.forEach(function(o){
    var sel = o.v.toLowerCase() === String(d.origem || '').toLowerCase();
    achou = achou || sel;
    ops += '<option value="' + esc(o.v) + '"' + (sel ? ' selected' : '') + ' data-radai-t="1">' + esc(o.rot) + '</option>';
   });
   if(d.origem && !achou) ops = '<option value="' + esc(d.origem) + '" selected data-radai-t="1">' + esc(d.origem) + ' &#8212; fora do protocolo</option>' + ops;
   if(!d.origem) ops = '<option value="" selected></option>' + ops;
   h += '<div class="prot-uniao prot-deriv">'
     + '<input type="text" maxlength="16" spellcheck="false" autocomplete="off" data-dnome="' + i + '" value="' + esc(d.nome) + '"'
     + ' placeholder="nome da estrutura, até 16 caracteres" aria-label="nome da estrutura, até 16 caracteres">'
     + '<select data-dorigem="' + i + '" aria-label="Origem">' + ops + '</select>'
     + '<span class="prot-forma" role="radiogroup" aria-label="Forma">'
     + '<button type="button" role="radio" aria-checked="' + (!anel && !menos) + '" data-dforma="' + i + '" data-v="solida" data-radai-frase>Sólida</button>'
     + '<button type="button" role="radio" aria-checked="' + anel + '" data-dforma="' + i + '" data-v="anel" data-radai-frase>Anel</button>'
     + '<button type="button" role="radio" aria-checked="' + menos + '" data-dforma="' + i + '" data-v="menos" data-radai-frase>Subtração</button></span>'
     + (menos ? protOQueSai(d, i, origens)
          + '<label class="prot-mm"><span data-radai-frase>Margem em volta do que sai (mm)</span><input type="number" step="0.5" min="0" max="50" data-dmed="mm" data-i="' + i + '" value="' + esc(protNumero(d.mm)) + '"></label>'
        : anel
        ? '<label class="prot-mm"><span data-radai-frase>De (mm)</span><input type="number" step="0.5" min="-50" max="50" data-dmed="de_mm" data-i="' + i + '" value="' + esc(protNumero(d.de_mm)) + '"></label>'
          + '<label class="prot-mm"><span data-radai-frase>Até (mm)</span><input type="number" step="0.5" min="-50" max="50" data-dmed="ate_mm" data-i="' + i + '" value="' + esc(protNumero(d.ate_mm)) + '"></label>'
        : '<label class="prot-mm"><span data-radai-frase>Margem (mm)</span><input type="number" step="0.5" min="-50" max="50" data-dmed="mm" data-i="' + i + '" value="' + esc(protNumero(d.mm)) + '"></label>')
     + '<button class="bt sec" type="button" data-dremover="' + i + '" data-radai-frase>Remover</button>'
     + '<div class="est-erro" id="prot_e_derivada_' + i + '"></div></div>';
  });
  if(!h) h = '<p class="est-vazio-p">' + frase('Nenhuma expansão, anel ou subtração.') + '</p>';
  html($('prot_derivadas'), h);
  protProntas();
 }
 function protVazias(){
  var h = '';
  (PROT.ed.vazias || []).forEach(function(v, i){
   h += '<div class="prot-uniao"><input type="text" maxlength="16" spellcheck="false" autocomplete="off" data-vazia="' + i + '" value="' + esc(v) + '"'
     + ' placeholder="nome da estrutura, até 16 caracteres" aria-label="nome da estrutura, até 16 caracteres">'
     + '<button class="bt sec" type="button" data-vremover="' + i + '" data-radai-frase>Remover</button>'
     + '<div class="est-erro" id="prot_e_vazia_' + i + '"></div></div>';
  });
  if(!h) h = '<p class="est-vazio-p">' + frase('Nenhuma estrutura vazia.') + '</p>';
  html($('prot_vazias'), h);
 }
 function protGrupos(ls){
  var hepat = ls.filter(function(l){ return /^liver_segment_[1-8]$/.test(l.chave_anatomica) });
  if(hepat.length !== 8) return ls;
  var grupo = Object.assign({}, hepat[0], {anatomico:_textoLocal('Segmentos hepáticos')+' I–VIII',
   grupo:hepat.map(function(l){return l.nome_padrao}), nome_padrao:'hepaticos_1_8'});
  return ls.filter(function(l){return !hepat.includes(l)}).concat(grupo);
 }
 function _textoLocal(t){
  if(window.radaiTraduzirFrase) return window.radaiTraduzirFrase(t) || t;
  return t;
 }
 function protMudar(n, ligado){
  var a = PROT.ed.estruturas, i = a.indexOf(n);
  if(n === 'PRV_DA_ai'){ PROT.ed.da_com_coracao = ligado; PROT.daJunto = false }
  if(ligado && i < 0) a.push(n);
  if(!ligado && i >= 0) a.splice(i, 1);
  // GUARDA: com o nódulo, os vasos do pulmão saem só em volta dele. Sem ele sairia a árvore inteira, que pesa no TPS; quem a quiser marca de novo.
  if(n === 'lung_nodules_ai'){
   var vasos = ligado ? [] : ['LungArteries_ai', 'LungVeins_ai'].filter(function(v){ return a.includes(v) });
   vasos.forEach(function(v){ a.splice(a.indexOf(v), 1) });
   texto($('prot_msg'), vasos.length ? 'Os vasos do pulmão saíram com o nódulo, porque são contornados em volta dele. Para levar a árvore inteira, marque-os de novo.' : '');
  }
  if(n !== 'Heart_ai') return;
  // GUARDA: o PRV_DA_ai entra com o Heart_ai em todo protocolo; só fica fora quando a pessoa o desmarca aqui.
  var da = a.indexOf('PRV_DA_ai');
  if(ligado && da < 0 && PROT.ed.modalidade === 'CT' && PROT.ed.da_com_coracao !== false){ a.push('PRV_DA_ai'); PROT.daJunto = true }
  if(!ligado && da >= 0 && PROT.daJunto){ a.splice(da, 1); PROT.daJunto = false }
 }
 var PECAS_DA_PELVE = @PECAS_DA_PELVE@;
 function protPerfil(){
  return PECAS_DA_PELVE.find(function(v){return v.de.some(function(n){return PROT.ed.estruturas.includes(n)})}) || {pecas: []};
 }
 function protPecaLigada(q){
  return (PROT.ed.pelve_somar ? PROT.ed.pelve_somar.includes(q.cod) : q.ligada) || q.nomes.some(function(n){return PROT.ed.estruturas.includes(n)});
 }
 function protSoma(){
  var cx = $('prot_soma'), pecas = protPerfil().pecas;
  cx.hidden = !pecas.length;
  html(cx, '<b id="prot_soma_t" data-radai-frase>Somar ao volume</b>' + pecas.map(function(q){
   return '<span><button type="button" data-peca="' + q.cod + '" aria-pressed="' + protPecaLigada(q) + '" data-radai-frase>' + esc(q.rotulo) + '</button>'
    + '<span class="ui-ajuda" tabindex="0" aria-label="ajuda">?<span class="ui-balao"><p data-radai-frase>' + esc(q.ajuda) + '</p></span></span></span>'}).join('')
   + '<span data-radai-frase>O resto do volume não muda.</span>');
 }
 $('prot_soma').addEventListener('click', function(ev){
  var b = ev.target.closest('[data-peca]'); if(!b) return;
  var cod = b.getAttribute('data-peca'), liga = b.getAttribute('aria-pressed') !== 'true', perfil = protPerfil(), pecas = perfil.pecas;
  // O volume do canal anal é o do reto com os externos, os inguinais e o canal.
  var quais = liga && cod === 'canal' ? ['externa', 'inguinal', 'canal'] : [cod];
  PROT.ed.pelve_somar = pecas.filter(function(q){return quais.includes(q.cod) ? liga : protPecaLigada(q)}).map(function(q){return q.cod});
  pecas.forEach(function(q){ if(quais.includes(q.cod)) q.nomes.forEach(function(n){protMudar(n, liga)}) });
  if(perfil.uniao) protMudar(perfil.uniao, !!PROT.ed.pelve_somar.length);
  protPintar();
  $('prot_soma').querySelector('[data-peca="' + cod + '"]').focus({preventScroll: true});
 });
 function protPintar(){
  if(!PROT.ed) return;
  protSoma();
  var mod = PROT.ed.modalidade, d = EST.cache[mod] || {linhas: []}, ls = linhas(mod);
  var tags = (EST.salvo.modo === 'proprios') ? EST.salvo.nomes : {};
  var unindo = PROT.unindo, listas = {prot_selecionadas:[], prot_corpo:[]};
  var pp = PROT.ed;
  var procura = {prot_selecionadas:$('prot_busca_sel').value, prot_corpo:$('prot_filtro').value};
  PROT.grupos = {};
  Array.prototype.forEach.call(document.querySelectorAll('.prot-col-unir'), function(th){ th.hidden = !unindo });
  protGrupos(ls).forEach(function(l, i){
   if(l.protocolo === false) return;
   var nomes = l.grupo || [l.nome_padrao], selecionados = nomes.filter(function(n){ return pp.estruturas.includes(n) });
   var sel = selecionados.length > 0, id = sel ? 'prot_selecionadas' : 'prot_corpo';
   var chave = l.nome_padrao, tag = l.grupo ? 'I–VIII' : (tags[chave] || chave);
   var valores = {anatomico:l.anatomico || '', nome:[tag].concat(nomes).join(' '), task:l.task || ''};
   var textoBusca = [valores.anatomico,valores.nome,valores.task,l.fonte || '',l.chave_anatomica,l.bloqueio || '',nomes.map(function(n){return tags[n]||''}).join(' ')].join(' ');
   if(l.task === 'hnlnl') textoBusca += ' linfonodos drenagens cervicais pescoço niveis cervical LNL';
   if(l.chave_anatomica === 'heart_ventricle_left') textoBusca += ' VE coração';
   if(l.chave_anatomica === 'heart_ventricle_right') textoBusca += ' VD coração';
   if(l.chave_anatomica === 'prv_da') textoBusca += ' DA LAD coronária coração';
   if(l.task === 'quiasma_hipofise') textoBusca += ' quiasma trato óptico hipófise haste infundíbulo sela crânio';
   if(/^vertebrae_[CTL]\d+$/.test(l.chave_anatomica)) textoBusca += ' coluna vértebras individuais';
   if(l.task.indexOf('lnl_pelvis') === 0) textoBusca += ' pelve drenagens pélvicas C19 linfonodos';
   if(l.fonte === 'NEURO RT') textoBusca += ' neuroanatomia encéfalo cérebro crânio';
   if(l.task === 'lnl_pelvis_reto') textoBusca += ' reto mesorreto';
   if(l.task === 'lnl_pelvis_loja') textoBusca += ' loja prostática próstata operada prostatectomia';
   if(!combinaColunas(id,valores) || !combinaTexto(textoBusca,procura[id])) return;
   PROT.grupos[chave] = nomes;
   var bloqueada = !!l.bloqueio;
   var linha = '<tr' + (bloqueada ? ' class="prot-indisp"' : '') + '><td><input type="checkbox" data-sel="' + esc(chave) + '"' + (sel ? ' checked' : '')
     + (bloqueada && !sel ? ' disabled' : '') + ' aria-labelledby="prot_n_' + i + '"></td>'
     + (unindo ? '<td><input type="checkbox" data-unir="' + esc(chave) + '"'
        + (bloqueada || chave.indexOf('ACHADO:')===0 ? ' disabled' : '')
        + (nomes.every(function(n){return PROT.marcadas[n]}) ? ' checked' : '') + ' aria-labelledby="prot_n_' + i + '"></td>' : '')
     + '<td><span data-radai-t="1">' + esc(l.anatomico || '—') + '</span>'
     + (l.achado ? '<span class="est-chip achado" data-radai-frase>ACHADO</span>' : '')
     + (bloqueada ? '<span class="est-sub" data-radai-frase>'+esc(l.bloqueio)+'</span>' : '') + '</td>'
     + '<td class="est-mono"><span id="prot_n_' + i + '" data-radai-t="1" translate="no">' + esc(tag) + '</span>'
     + (l.grupo ? '<span class="est-sub">'+selecionados.length+'/8</span>' : tag !== chave ? '<span class="est-sub" data-radai-t="1" translate="no">' + esc(chave) + '</span>' : '')
     + (l.opcional ? CHIP_OPCIONAL : '') + '</td>'
     + '<td class="est-mono" data-radai-t="1" translate="no">' + esc(l.task) + fonteDaLinha(l) + '</td></tr>';
   listas[id].push({html:linha, valores:valores, nomes:nomes, bloqueada:bloqueada, comando:chave.indexOf('ACHADO:')===0});
  });
  Object.keys(listas).forEach(function(id){
   var a = listas[id];
   ordenarColunas(id,a);
   $(id).innerHTML = a.map(function(r){return r.html}).join('') || '<tr><td colspan="5" class="est-vazio">' + frase(d.erro || 'Nenhuma estrutura com este filtro.') + '</td></tr>';
   var b = $(id+'_lote');
   b.nomes = a.filter(function(r){return !r.bloqueada && !r.comando}).flatMap(function(r){return r.nomes});
   b.disabled = !b.nomes.length || ![procura[id]].concat(Object.values(ORDENS[id].filtros)).some(function(x){return x.trim()});
   b.querySelector('b').textContent = ' ('+ b.nomes.length +')';
  });
  protUnioes(); protDerivadas(); protVazias(); protAchado(); retraduzir();
 }
 function protAbrir(p){
  PROT.ed = p ? JSON.parse(JSON.stringify(p))
              : {id: '', nome: '', modalidade: EST.mod || 'CT', estruturas: [], merges: []};
  PROT.daJunto = false;
  if(PROT.ed.modalidade === 'CT' && PROT.ed.da_com_coracao !== false && PROT.ed.estruturas.includes('Heart_ai') && !PROT.ed.estruturas.includes('PRV_DA_ai')) PROT.ed.estruturas.push('PRV_DA_ai');
  PROT.ed.derivadas = PROT.ed.derivadas || [];
  PROT.ed.vazias = PROT.ed.vazias || [];
  PROT.unindo = false; PROT.marcadas = {};
  $('prot_nome').value = PROT.ed.nome;
  $('prot_filtro').value = '';
  $('prot_busca_sel').value = '';
  ['prot_selecionadas','prot_corpo'].forEach(function(id){
   ORDENS[id].filtros={};
   $(id).closest('table').querySelectorAll('.est-col-filtro').forEach(function(c){ c.value='' });
  });
  segDefinir($('prot_modal'), PROT.ed.modalidade);
  $('prot_uniao_form').hidden = true; $('prot_uniao_abre').hidden = false;
  $('prot_editor').hidden = false;
  texto($('prot_msg'), '');
  protErros({});
  estCarregar(PROT.ed.modalidade, protPintar);
  try{ $('prot_editor').scrollIntoView({block: 'nearest'}) }catch(e){}
  $('prot_nome').focus();
 }
 function protFechar(){
  var volta = PROT.modo === 'duplicar' ? $('prot_dup') : $('prot_novo');
  protRecolher(); protModo(''); volta.focus();
 }
 $('prot_novo').addEventListener('click', function(){
  if(PROT.modo === 'novo' && PROT.ed){ $('prot_nome').focus(); return }
  protModo('novo'); protAbrir(null);
 });
 $('prot_dup').addEventListener('click', function(){
  if(PROT.modo === 'duplicar'){
   if(PROT.ed){ try{ $('prot_padrao').scrollIntoView({block: 'nearest'}) }catch(e){} return }
   protModo(''); return;
  }
  protRecolher(); protModo('duplicar');
  try{ $('prot_padrao').scrollIntoView({block: 'nearest'}) }catch(e){}
 });
 $('prot_cancelar').addEventListener('click', protFechar);
 $('prot_modal').addEventListener('change', function(){
  if(!PROT.ed) return;
  PROT.ed.modalidade = this.value;
  estCarregar(PROT.ed.modalidade, function(){
   var ok = {};
   linhas(PROT.ed.modalidade).forEach(function(l){ ok[l.nome_padrao] = 1 });
   PROT.ed.estruturas = PROT.ed.estruturas.filter(function(n){ return ok[n] });
   PROT.ed.merges = PROT.ed.merges.filter(function(m){ return m.de.every(function(n){ return ok[n] }) });
   PROT.ed.merges.forEach(function(m){ ok[String(m.nome).toLowerCase()] = 1 });
   PROT.ed.derivadas = (PROT.ed.derivadas || []).filter(function(d){
    return [d.origem].concat(d.menos || []).every(function(n){ return ok[n] || ok[String(n).toLowerCase()] }) });
   protPintar();
  });
 });
 $('prot_busca_sel').addEventListener('input', protPintar);
 var tProt = null;
 $('prot_filtro').addEventListener('input', function(){
  if(tProt) clearTimeout(tProt);
  tProt = setTimeout(protPintar, 160);
 });
 function mudarEstrutura(ev){
  var c = ev.target;
  if(!c || !PROT.ed) return;
  var n = c.getAttribute('data-sel');
  if(n){
   (PROT.grupos[n] || [n]).forEach(function(k){protMudar(k,c.checked)});
   protPintar();
   var linha = Array.from(document.querySelectorAll('#prot_editor input[data-sel]')).find(function(e){return e.getAttribute('data-sel') === n;});
   if(linha) linha.focus({preventScroll:true});
   return;
  }
  var u = c.getAttribute('data-unir');
  if(u) (PROT.grupos[u] || [u]).forEach(function(k){if(c.checked) PROT.marcadas[k]=1; else delete PROT.marcadas[k]});
 }
 $('prot_corpo').addEventListener('change', mudarEstrutura);
 $('prot_selecionadas').addEventListener('change', mudarEstrutura);
 $('prot_unioes').addEventListener('input', function(ev){
  var i = ev.target.getAttribute ? ev.target.getAttribute('data-uniao') : null;
  if(i === null || !PROT.ed) return;
  var antes = String(PROT.ed.merges[+i].nome || '').toLowerCase();
  (PROT.ed.derivadas || []).forEach(function(d){
   if(antes && String(d.origem || '').toLowerCase() === antes) d.origem = ev.target.value;
   if(antes && d.menos) d.menos = d.menos.map(function(n){ return String(n).toLowerCase() === antes ? ev.target.value : n }) });
  PROT.ed.merges[+i].nome = ev.target.value;
  var m = motivoDoNome(ev.target.value);
  html($('prot_e_uniao_' + i), m ? frase(m) : '');
  retraduzir();
 });
 $('prot_unioes').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-desfazer]') : null;
  if(!b || !PROT.ed) return;
  PROT.ed.merges.splice(+b.getAttribute('data-desfazer'), 1);
  protPintar();
 });
 $('prot_unir').addEventListener('click', function(){
  PROT.unindo = true; PROT.marcadas = {};
  $('prot_uniao_abre').hidden = true; $('prot_uniao_form').hidden = false;
  $('prot_uniao_nome').value = ''; html($('prot_e_uniao'), '');
  protPintar();
  $('prot_uniao_nome').focus();
 });
 function protUniaoFechar(){
  PROT.unindo = false; PROT.marcadas = {};
  $('prot_uniao_form').hidden = true; $('prot_uniao_abre').hidden = false;
  protPintar();
 }
 $('prot_uniao_cancelar').addEventListener('click', protUniaoFechar);
 $('prot_uniao_criar').addEventListener('click', function(){
  var nome = $('prot_uniao_nome').value, de = Object.keys(PROT.marcadas);
  var m = nome ? motivoDoNome(nome) : MOTIVO.semNome;
  if(!m && de.length < 2) m = MOTIVO.curta;
  if(m){ html($('prot_e_uniao'), frase(m)); retraduzir(); return }
  PROT.ed.merges.push({nome: nome, de: de});
  protUniaoFechar();
 });
 $('prot_derivar').addEventListener('click', function(){
  if(!PROT.ed) return;
  var o = protOrigens()[0];
  PROT.ed.derivadas.push({nome: '', origem: o ? o.v : '', forma: 'solida', mm: 5});
  protDerivadas(); retraduzir();
  var c = document.querySelector('[data-dnome="' + (PROT.ed.derivadas.length - 1) + '"]');
  if(c) c.focus();
 });
 $('prot_derivadas').addEventListener('input', function(ev){
  var t = ev.target, d;
  if(!PROT.ed || !t.getAttribute) return;
  if(t.hasAttribute('data-dnome')){
   d = PROT.ed.derivadas[+t.getAttribute('data-dnome')]; if(!d) return;
   d.nome = t.value;
   var m = motivoDoNome(t.value);
   html($('prot_e_derivada_' + t.getAttribute('data-dnome')), m ? frase(m) : ''); retraduzir();
   return;
  }
  if(t.hasAttribute('data-dmed')){
   d = PROT.ed.derivadas[+t.getAttribute('data-i')]; if(!d) return;
   d[t.getAttribute('data-dmed')] = t.value === '' ? null : Number(t.value);
  }
 });
 $('prot_derivadas').addEventListener('change', function(ev){
  var t = ev.target;
  if(!PROT.ed || !t.hasAttribute) return;
  if(t.hasAttribute('data-dtirar') && t.value){
   var i = t.getAttribute('data-dtirar'), sai = PROT.ed.derivadas[+i];
   if(!sai) return;
   sai.menos = (sai.menos || []).concat(t.value);
   protDerivadas(); retraduzir();
   var volta = document.querySelector('[data-dtirar="' + i + '"]') || document.querySelector('[data-dmed="mm"][data-i="' + i + '"]');
   if(volta) volta.focus();
   return;
  }
  if(!t.hasAttribute('data-dorigem')) return;
  var d = PROT.ed.derivadas[+t.getAttribute('data-dorigem')];
  if(!d) return;
  d.origem = t.value;
  if(d.forma === 'menos'){
   d.menos = (d.menos || []).filter(function(n){ return n !== d.origem });
   protDerivadas(); retraduzir();
   var f = document.querySelector('[data-dorigem="' + t.getAttribute('data-dorigem') + '"]');
   if(f) f.focus();
  }
 });
 $('prot_derivadas').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-dforma],[data-dremover],[data-dsai]') : null;
  if(!b || !PROT.ed) return;
  if(b.hasAttribute('data-dsai')){
   var deQuem = b.getAttribute('data-dsai');
   PROT.ed.derivadas[+deQuem].menos.splice(+b.getAttribute('data-k'), 1);
   protDerivadas(); retraduzir();
   var volta = document.querySelector('[data-dtirar="' + deQuem + '"]');
   if(volta) volta.focus();
   return;
  }
  if(b.hasAttribute('data-dremover')){
   PROT.ed.derivadas.splice(+b.getAttribute('data-dremover'), 1);
   protDerivadas(); retraduzir(); return;
  }
  var i = +b.getAttribute('data-dforma'), d = PROT.ed.derivadas[i], v = b.getAttribute('data-v');
  if(!d || d.forma === v) return;
  d.forma = v;
  if(v === 'anel'){ if(d.de_mm == null) d.de_mm = 0; if(d.ate_mm == null) d.ate_mm = Math.max(5, Math.abs(d.mm || 10)); }
  else if(v === 'menos'){ d.menos = d.menos || []; d.mm = Math.abs(d.mm == null ? 5 : d.mm); }
  else if(!d.mm) d.mm = d.ate_mm || 5;
  protDerivadas(); retraduzir();
  var f = document.querySelector('[data-dforma="' + i + '"][data-v="' + v + '"]');
  if(f) f.focus();
 });
 $('prot_vazia_nova').addEventListener('click', function(){
  if(!PROT.ed) return;
  PROT.ed.vazias.push('');
  protVazias(); retraduzir();
  var c = document.querySelector('[data-vazia="' + (PROT.ed.vazias.length - 1) + '"]');
  if(c) c.focus();
 });
 $('prot_vazias').addEventListener('input', function(ev){
  var t = ev.target;
  if(!PROT.ed || !t.hasAttribute || !t.hasAttribute('data-vazia')) return;
  PROT.ed.vazias[+t.getAttribute('data-vazia')] = t.value;
 });
 $('prot_vazias').addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('[data-vremover]') : null;
  if(!b || !PROT.ed) return;
  PROT.ed.vazias.splice(+b.getAttribute('data-vremover'), 1);
  protVazias(); retraduzir();
 });
 function protSalvar(){
  if(!PROT.ed || PROT.salvando) return;
  var b = $('prot_salvar');
  PROT.salvando = true; b.disabled = true; b.setAttribute('aria-busy', 'true');
  var corpo = Object.assign({}, PROT.ed, {nome: $('prot_nome').value, modalidade: $('prot_modal').value});
  var parado = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function soltar(){ PROT.salvando = false; b.disabled = false; b.removeAttribute('aria-busy') }
  pedir('/api/config/protocolos', {protocolo: corpo}).then(function(d){
   if(d && d.ok){
    b.setAttribute('data-ok', 'true');
    setTimeout(function(){
     b.removeAttribute('data-ok'); soltar();
     PROT.novo = (d.protocolo || {}).id || '';
     protFechar(); protCarregar();
     texto($('prot_lista_msg'), 'Protocolo salvo.', 'ok');
    }, parado ? 0 : 520);
    return;
   }
   soltar();
   protErros((d && d.erros) || {});
   texto($('prot_msg'), (d && d.erro) || 'Nada foi gravado: confira os campos marcados.', 'ruim');
  }).catch(function(){ soltar(); texto($('prot_msg'), 'Não consegui gravar.', 'ruim') });
 }
 $('prot_salvar').addEventListener('click', protSalvar);
 function baixarConfiguracoes(dados, prefixo){
  var dt = new Date(), z = function(x){ return ('0' + x).slice(-2) };
  var url = URL.createObjectURL(new Blob([JSON.stringify(dados, null, 1)], {type:'application/json'}));
  var a = document.createElement('a');
  a.href = url; a.download = prefixo + dt.getFullYear() + z(dt.getMonth()+1) + z(dt.getDate()) + '.json'; a.hidden = true;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function(){ URL.revokeObjectURL(url) }, 5000);
 }

@JS_TRANSFER_UNIFICADA@
 function guiaVer(){
  var b = $('gu_bloco');
  if(b) b.hidden = (typeof window.radaiGuiaAbrir !== 'function');
 }
 $('gu_ver').addEventListener('click', function(){
  if(typeof window.radaiGuiaAbrir === 'function') window.radaiGuiaAbrir();
 });
 guiaVer();
 window.addEventListener('load', guiaVer);
 setTimeout(guiaVer, 1500);

 window.estFavoritaProcurar = function(){
  var campo = $('f_PASTA_FAVORITA');
  if(!campo || campo.getAttribute('data-procurar') === '1') return;
  campo.setAttribute('data-procurar', '1');
  var b = document.createElement('button');
  b.type = 'button'; b.className = 'sec'; b.id = 'fav_procurar';
  b.setAttribute('data-radai-frase', '');
  b.textContent = 'Procurar…';
  campo.parentNode.insertBefore(b, campo.nextSibling);
  b.addEventListener('click', function(){
   if(typeof window.uiExplorador !== 'function') return;
   window.uiExplorador({titulo: 'Pasta favorita', origem: b, inicial: campo.value || '',
    aoUsar: function(c){
     campo.value = c || '';
     campo.dispatchEvent(new Event('input', {bubbles: true}));
     campo.dispatchEvent(new Event('change', {bubbles: true}));
    }});
  });
  retraduzir();
 };

 var sec = $('ps_estruturas');
 function talvezCarregar(){
  if(sec && !sec.hidden && !EST.carregado) estCarregar(EST.mod, function(){ estConferir(); estPintar() });
 }
 if(sec && window.MutationObserver){
  new MutationObserver(talvezCarregar).observe(sec, {attributes: true, attributeFilter: ['hidden', 'class']});
 }
 estacao();
 protCarregar(); protPadraoCarregar();
 talvezCarregar();
 window.estFavoritaProcurar();
})();
</script>
"""


def aplicar(pagina):
    import json
    import radai_config_painel as painel
    import radai_pelve
    import radai_watcher_tela as watcher
    pagina = pagina.replace("@DIALOG_TRANSFER@", painel.HTML)
    geral = GERAL.replace(u'<div id="cfg_watcher"></div>', watcher.cartao_html())
    for marca, valor in ((MARCA_GERAL, geral), (MARCA_SECAO, SECAO),
                         (MARCA_CSS, CSS + painel.CSS), (MARCA_JS, JS.replace("@JS_TRANSFER_UNIFICADA@", painel.JS)
                          .replace("@PECAS_DA_PELVE@", json.dumps(radai_pelve.pecas_da_edicao(), ensure_ascii=False)))):
        pagina = pagina.replace(marca, valor)
    return watcher.aplicar(pagina)


def montar(app, caminho, chaves=(), modelo=u"", registrar=None, versao=None, padroes=None, editaveis=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse

    todas = [k for k in (chaves or ())]

    def _log(msg):
        if not registrar:
            return
        try:
            registrar(msg)
        except Exception:
            pass

    import radai_config
    try:
        radai_config.migrar_protocolos(caminho)
    except (OSError, ValueError, TypeError, AttributeError) as erro:
        _log("Não foi possível atualizar os protocolos no disco. Mantida a leitura compatível. " + str(erro))

    async def _corpo(request):
        try:
            bruto = bytearray()
            async for parte in request.stream():
                if len(parte) > TETO_DO_CORPO - len(bruto):
                    return None
                bruto.extend(parte)
        except Exception:
            return {}
        try:
            c = json.loads((bruto or b"{}").decode("utf-8") or u"{}")
        except Exception:
            return {}
        return c if isinstance(c, dict) else {}

    def _grande():
        return JSONResponse({"ok": False, "erro": u"pedido grande demais"},
                            status_code=413)

    def _versao():
        try:
            return (versao() if callable(versao) else versao) or u""
        except Exception:
            return u""

    @app.get("/api/config/estacao")
    def _estacao():
        _t, v = radai_config.ler_arquivo(caminho)
        tps = radai_config.tps_canonico(v.get("TPS_DESTINO", u""))
        n = radai_config.ler_nomes(caminho)
        fav = (v.get("PASTA_FAVORITA") or u"").split(u"#")[0].strip().strip(u'"')
        return {"tps": tps, "tps_em_vigor": tps or radai_config.TPS_VALIDOS[0],
                "rotulos": radai_config.TPS_ROTULOS, "favorita": fav,
                "modo": n["modo"], "nomes": len(n["nomes"]),
                "protocolos": len(radai_config.ler_protocolos(caminho)),
                "envio": radai_config.envio_externo(caminho)}

    @app.post("/api/config/envio")
    async def _envio(request: Request):
        c = await _corpo(request)
        if c is None:
            return _grande()
        permitir = c.get("envio") is True
        ok, erro = radai_config.gravar_envio_externo(caminho, permitir, modelo=modelo)
        if not ok:
            return JSONResponse({"ok": False, "erro": erro}, status_code=400)
        _log(u"conexoes externas %s pela tela de configuracoes"
             % (u"permitidas" if permitir else u"desligadas"))
        return {"ok": True, "envio": permitir}

    @app.post("/api/config/tps")
    async def _tps(request: Request):
        c = await _corpo(request)
        if c is None:
            return _grande()
        ok, erro = radai_config.gravar_tps(caminho, c.get("tps"), modelo=modelo)
        if not ok:
            return JSONResponse({"ok": False, "erro": erro}, status_code=400)
        t = radai_config.tps_canonico(c.get("tps"))
        _log(u"anel dos contornos: TPS_DESTINO=%s (%s), gravado pela tela de "
             u"configuracoes" % (t, radai_config.rotulo_do_tps(t)))
        return {"ok": True, "tps": t, "rotulo": radai_config.rotulo_do_tps(t)}

    @app.get("/api/config/estruturas")
    def _estruturas(modalidade: str = "CT", idioma: str = u"pt-BR"):
        mod = radai_config.modalidade_canonica(modalidade) or "CT"
        linhas, erro = radai_config.linhas_da_tabela(mod)
        achados = radai_config.tasks_de_achado()
        for l in linhas:
            l["anatomico"] = radai_config.nome_anatomico(l["chave_anatomica"],
                                                         idioma)
            l["achado"] = bool(l.get("achado")) or l["task"] in achados
        import engine
        for l in linhas:
            # GUARDA: o RTSTRUCT tira a cor da chave, e a do nome com sufixo sai outra.
            l["cor_padrao"] = list(engine._color(l["chave_anatomica"]))
        n = radai_config.ler_nomes(caminho)
        return {"modalidade": mod, "linhas": linhas, "erro": erro,
                "modo": n["modo"], "nomes": n["nomes"], "cores": n["cores"]}

    @app.post("/api/config/nomes")
    async def _nomes(request: Request):
        c = await _corpo(request)
        if c is None:
            return _grande()
        ok, r = radai_config.gravar_nomes(
            c.get("modo"), c.get("nomes") or {},
            radai_config.estruturas_por_modalidade(), caminho_cfg=caminho, cores=c.get("cores"))
        if ok:
            _log(u"nomes das estruturas: modo=%s, %d nome(s) proprio(s), "
                 u"gravado pela tela de configuracoes" % (r["modo"], len(r["nomes"])))
        return r

    @app.get("/api/config/protocolos")
    def _protocolos():
        return {"protocolos": radai_config.ler_protocolos(caminho)}

    @app.get("/api/config/protocolos/padrao")
    def _protocolos_padrao():

        na_lista = {p["id"] for p in radai_config.ler_protocolos(caminho)}
        return {"protocolos": [p for p in radai_config.protocolos_padrao_como_proprios()
                               if not (p.get("exemplo") and p["cod"] in na_lista)]}

    @app.post("/api/config/protocolos")
    async def _gravar_protocolo(request: Request):
        c = await _corpo(request)
        if c is None:
            return _grande()
        bruto = c.get("protocolo") if isinstance(c.get("protocolo"), dict) else {}
        mod = radai_config.modalidade_canonica(bruto.get("modalidade"))
        linhas, _erro = radai_config.linhas_da_tabela(mod) if mod else ([], u"")
        ok, r = radai_config.gravar_protocolo(bruto, linhas, caminho_cfg=caminho)
        if ok:
            p = r["protocolo"]
            _log(u"protocolo proprio gravado pela tela: %s (%s, %d estrutura(s), "
                 u"%d uniao(oes)%s)" % (p["nome"], p["modalidade"],
                                        len(p["estruturas"]), len(p["merges"]),
                                        u", procura ACHADO" if p["tem_achado"]
                                        else u""))
        return r

    @app.post("/api/config/protocolos/apagar")
    async def _apagar_protocolo(request: Request):
        c = await _corpo(request)
        if c is None:
            return _grande()
        ok, erro = radai_config.apagar_protocolo(u"%s" % (c.get("id") or u""),
                                                 caminho_cfg=caminho)
        if ok:
            _log(u"protocolo proprio apagado pela tela de configuracoes")
        return {"ok": ok, "erro": erro}

    async def _personalizadas(request, operacao):
        from urllib.parse import urlsplit
        from fastapi.concurrency import run_in_threadpool
        origem = request.headers.get("origin")
        if origem and origem != str(request.base_url).rstrip("/"):
            try:
                url = urlsplit(origem)
                mesma = (url.scheme, url.netloc) == (request.url.scheme, request.url.netloc)
            except ValueError:
                mesma = False
            if not mesma:
                return JSONResponse({"ok": False, "erro": "Origem do pedido inválida."}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"ok": False, "erro": "Origem do pedido inválida."}, status_code=403)
        c = await _corpo(request)
        if c is None:
            return _grande()
        def executar():
            if operacao == "exportar":
                return radai_config.exportar_personalizadas(caminho, _versao())
            return radai_config.transferir_personalizadas(c, caminho, radai_config.estruturas_por_modalidade(),
                                                         aplicar=operacao == "importar")
        try:
            resposta = await run_in_threadpool(executar)
        except radai_config.ErroPersonalizacao as e:
            return JSONResponse({"ok": False, "erro": str(e), "detalhes": e.detalhes}, status_code=e.status)
        except (OSError, ValueError, KeyError, RecursionError):
            return JSONResponse({"ok": False, "erro": "Não foi possível ler ou gravar as personalizações."},
                                status_code=500)
        if operacao == "importar":
            _log("Importação de personalizações: %d protocolo(s) adicionado(s), %d substituído(s)."
                 % (resposta["adicionados"], resposta["substituidos"]))
        return resposta

    @app.post("/api/config/personalizadas/exportar")
    async def _exportar_personalizadas(request: Request):
        return await _personalizadas(request, "exportar")

    @app.post("/api/config/personalizadas/previa")
    async def _previa_personalizadas(request: Request):
        return await _personalizadas(request, "previa")

    @app.post("/api/config/personalizadas/importar")
    async def _importar_personalizadas(request: Request):
        return await _personalizadas(request, "importar")

    async def transferencia(request, operacao):
        import radai_config_transferencia as trans
        from fastapi.concurrency import run_in_threadpool
        if (request.headers.get("sec-fetch-site") == "cross-site"
                or request.headers.get("origin", str(request.base_url).rstrip("/")).rstrip("/")
                != str(request.base_url).rstrip("/")):
            return JSONResponse({"ok": False, "erro": "Origem do pedido inválida."}, status_code=403)
        c = await _corpo(request)
        if c is None:
            return _grande()
        def executar():
            if operacao == "exportar":
                return trans.exportar(caminho, todas, _versao(),
                                      c.get("secoes", list(trans.SECOES)), c.get("aparencia", {}))
            if operacao == "desfazer":
                return trans.desfazer(caminho)
            precisa_catalogo = (operacao != "salvar" or "nomes" in c or "protocolo" in c)
            estruturas = radai_config.estruturas_por_modalidade() if precisa_catalogo else {}
            if operacao == "salvar":
                return trans.salvar(c, caminho, todas if editaveis is None else list(editaveis) + ["TPS_DESTINO"],
                                    padroes or {}, estruturas, modelo)
            return trans.transferir(c, caminho, todas, estruturas, modelo, aplicar=operacao == "importar")
        try:
            return await run_in_threadpool(executar)
        except radai_config.ErroPersonalizacao as exc:
            return JSONResponse({"ok": False, "erro": str(exc), "detalhes": list(exc.detalhes)},
                                status_code=exc.status)
        except (ValueError, OSError) as exc:
            return JSONResponse({"ok": False, "erro": str(exc)}, status_code=400)

    @app.post("/api/config/exportar")
    async def _exportar(request: Request):
        return await transferencia(request, "exportar")

    @app.post("/api/config/importar/previa")
    async def _previa(request: Request):
        return await transferencia(request, "previa")

    @app.post("/api/config/importar")
    async def _importar(request: Request):
        return await transferencia(request, "importar")

    @app.post("/api/config/estacao/salvar")
    async def _salvar_estacao(request: Request):
        return await transferencia(request, "salvar")

    @app.post("/api/config/importar/desfazer")
    async def _desfazer(request: Request):
        return await transferencia(request, "desfazer")

    return app
