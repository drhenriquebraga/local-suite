// Validação compartilhada pela Local Suite e pela THE FORGE.
// Receita Error state shake, https://transitions.dev/transitions/error-state-shake/
(function () {
  'use strict';
  if (window.uiErroCampo) return;
  const estilo = document.createElement('style');
  estilo.textContent = `
:root {
  --shake-distance: 6px;
  --shake-overshoot: 4px;
  --shake-dur-a: 80ms;
  --shake-dur-b: 60ms;
  --shake-ease: cubic-bezier(0.22, 1, 0.36, 1);
  --revert-hold: 3000ms;
  --revert-dur: 280ms;
}


.t-input {
  transition: border-color 150ms ease-out;
  will-change: transform;
}
.t-input.is-error {

  transition: border-color var(--revert-dur, 280ms) ease-out;
}


.t-error-msg {
  opacity: 0;
  visibility: hidden;
  transition:
    opacity    var(--revert-dur, 280ms) ease-out,
    visibility 0s linear var(--revert-dur, 280ms);
}
.t-input-wrap.is-error .t-error-msg {
  opacity: 1;
  visibility: visible;
  transition:
    opacity    var(--revert-dur, 280ms) ease-out,
    visibility 0s linear 0s;
}


.t-input.is-shaking {
  animation: t-input-shake calc(
      var(--shake-dur-a) * 2 + var(--shake-dur-b) * 2
    ) linear;
}
@keyframes t-input-shake {
  0%      { transform: translateX(0);                                 animation-timing-function: var(--shake-ease); }
  28.57%  { transform: translateX(var(--shake-distance));             animation-timing-function: var(--shake-ease); }
  57.14%  { transform: translateX(calc(var(--shake-distance) * -1)); animation-timing-function: var(--shake-ease); }
  78.57%  { transform: translateX(var(--shake-overshoot));            animation-timing-function: var(--shake-ease); }
  100%    { transform: translateX(0); }
}

@media (prefers-reduced-motion: reduce) {
  .t-input { animation: none !important; transform: none !important; }
}

.t-input.is-error { border-color:#f18880 !important; outline:1px solid #f18880;outline-offset:2px }
.t-error-msg { display:block;font-size:13px;line-height:1.45;color:#fcaba3;margin:6px 0;overflow-wrap:anywhere }
@media (prefers-reduced-motion: reduce) { .t-input,.t-error-msg { transition:none!important } }
`;
  document.head.appendChild(estilo);
  let seq = 0, primeiro = true;
  const ativos = new Map();
  function limpar(campo) {
    const item = ativos.get(campo);
    if (!item) return;
    clearTimeout(item.tempo);
    campo.classList.remove('is-error','is-shaking','t-input');
    campo.removeAttribute('aria-invalid');
    if (item.aviso) {
      item.aviso.remove();
      if (item.descricao) campo.setAttribute('aria-describedby',item.descricao);
      else campo.removeAttribute('aria-describedby');
    }
    ativos.delete(campo);
  }
  function erro(campo, texto, destacar = true) {
    if (!campo || !campo.isConnected) return;
    limpar(campo);
    const item = { descricao:campo.getAttribute('aria-describedby') };
    ativos.set(campo,item);
    campo.setAttribute('aria-invalid','true');
    campo.classList.add('t-input','is-error');
    if (texto) {
      item.aviso = document.createElement('span');
      item.aviso.className = 't-input-wrap';
      const msg = document.createElement('span');
      msg.id = 'ls-erro-' + (++seq);
      msg.className = 't-error-msg';
      msg.setAttribute('role','alert');
      msg.textContent = texto;
      item.aviso.appendChild(msg);
      (campo.closest('.rotulo-forge') || campo).after(item.aviso);
      campo.setAttribute('aria-describedby', [item.descricao,msg.id].filter(Boolean).join(' '));
      void msg.offsetWidth;
      item.aviso.classList.add('is-error');
    }
    if (destacar) {
      campo.scrollIntoView({block:'nearest',behavior:'instant'});
      campo.focus({preventScroll:true});
      campo.classList.remove('is-shaking');
      void campo.offsetWidth;
      campo.classList.add('is-shaking');
      item.tempo = setTimeout(() => campo.classList.remove('is-shaking'),300);
    }
    if (!texto) item.tempo = setTimeout(() => limpar(campo),3280);
    return campo;
  }
  window.uiErroCampo = erro;
  document.addEventListener('invalid', e => {
    if (!e.target.matches('input,textarea,select') || !e.target.getClientRects().length) return;
    e.preventDefault();
    erro(e.target, e.target.validationMessage, primeiro);
    if (primeiro) { primeiro = false; setTimeout(() => { primeiro = true; },0); }
  },true);
  for (const tipo of ['input','change']) document.addEventListener(tipo, e => {
    for (const campo of ativos.keys()) if (!campo.isConnected || campo.contains(e.target)) limpar(campo);
  },true);
  window.addEventListener('hashchange', () => { for (const campo of ativos.keys()) limpar(campo); });
})();
