/* THE FORGE. As coordenadas da abertura e do horizonte são frações da arte.
   O céu tem profundidade própria. A nave e os rastros passam atrás da borda da estação. */
(() => {
  'use strict';
  const tau = Math.PI * 2;
  const cores = ['118,218,255', '89,142,255', '178,147,255', '255,207,124'];
  function halo(rgb) {
    const sprite = document.createElement('canvas');
    sprite.width = sprite.height = 128;
    const c = sprite.getContext('2d'), luz = c.createRadialGradient(64,64,0,64,64,64);
    for (const [n, a] of [[0,1],[.055,.94],[.14,.51],[.34,.19],[.63,.054],[1,0]]) {
      luz.addColorStop(n, 'rgba(' + rgb + ',' + a + ')');
    }
    c.fillStyle = luz; c.fillRect(0,0,128,128);
    return sprite;
  }

  function montar(raiz, tela) {
    const c = tela.getContext('2d', {alpha:true});
    if (!c) return () => {};
    const abortar = new AbortController(), opts = { signal:abortar.signal };
    const reduzir = matchMedia('(prefers-reduced-motion: reduce)');
    let saiu = false, fora = false;
    const luzes = cores.map(halo);
    let semente = 7321;
    const acaso = () => (semente = (Math.imul(1664525,semente) + 1013904223) >>> 0) / 4294967296;
    const estrelas = Array.from({length:470}, () => ({
      u:acaso()-.5, v:acaso()-.5, z:.4 + 2.4*acaso(), fase:tau*acaso(),
      matiz:Math.floor(acaso()*3), luz:.15 + .72*acaso()
    }));
    const cartas = Array.from(raiz.querySelectorAll('.md-fer'));
    let w, h, escala, px=0, py=0, alvoX=0, alvoY=0, luzCarta=0, setor=0;
    let tempo=0, anterior=0, quadro=0;

    function brilho(x,y,rx,ry,tom,forca) {
      c.globalAlpha = Math.min(1, Math.max(0,forca));
      c.drawImage(luzes[tom],x-rx,y-ry,2*rx,2*ry);
    }
    function ceu(t) {
      // Perspectiva de uma câmera que atravessa o campo estelar. Recicla só no plano mais distante.
      for (const a of estrelas) {
        const z = .4 + (a.z - .4 + 2.4 - (t*.021 % 2.4)) % 2.4;
        const x = (a.u*w - px*20*escala)/z;
        const y = (a.v*h - py*14*escala)/z;
        if ((x/(w*.39))**2 + (y/(h*.65))**2>1) continue;
        const k = Math.min(1,(z-.4)*3,(2.8-z)*4);
        const r = Math.max(.53,escala*1.24/z);
        const l = a.luz*k*(.77+.21*Math.sin(t*1.14+a.fase));
        if (r>1.2) brilho(x,y,6*r,6*r,a.matiz,l*.75);
        c.fillStyle = '#dbeeff';c.globalAlpha=l;c.fillRect(x-r*.55,y-r*.55,r*1.1,r*1.1);
      }
    }
    function orbita(t, n, pista, periodo, fase, tom) {
      // Trilhos em planos diferentes. As estações próximas ocultam a parte inferior da elipse.
      const lateral = n%2 ? -1 : 1;
      const angulo = fase + lateral*t*tau/periodo;
      const a = pista*w, b = pista*h*1.71;
      const x0 = px*escala*(pista-.38)*85, y0 = py*escala*(pista-.38)*55;
      const x = x0+a*Math.cos(angulo), y = y0+b*Math.sin(angulo);
      const potencia = Math.min(1,(.54*h-y)/(.15*h));
      if (potencia<=0) return;
      const celeridade = Math.hypot(a*Math.sin(angulo),b*Math.cos(angulo));
      const ponta = Math.atan2(lateral*b*Math.cos(angulo),-lateral*a*Math.sin(angulo));
      c.save(); c.translate(x0,y0);
      c.lineWidth = Math.max(.8,1.25*escala); c.strokeStyle = 'rgb('+cores[tom]+')';
      for (let j=0;j<20;j++) {
        const alongar = Math.min(.017,6*escala/celeridade);
        const a0 = angulo-lateral*alongar*j;
        c.globalAlpha = potencia * .88*(1-j/20)**2;
        c.beginPath(); c.ellipse(0,0,a,b,0,a0-lateral*alongar,a0,lateral<0); c.stroke();
      }
      c.restore();
      c.save();c.translate(x,y);c.rotate(ponta);
      const k=Math.max(.65,escala)*(.94+.23*Math.cos(angulo));
      c.scale(k,k);
      brilho(0,0,49,33,tom,.66*potencia);
      brilho(-4,0,34,4,tom,.97*potencia);
      c.fillStyle='#fdfdff';c.globalAlpha=potencia;
      c.beginPath();c.ellipse(0,0,3.65,1.45,0,0,tau);c.fill();
      c.restore();
    }
    function nave(t, lado, atraso) {
      // Deslocamento retilíneo no espaço em direção ao observador.
      const f=(t/24+atraso)%1, z=5-4.5*f;
      const k=1/z, alfa=Math.min(1,f*6,(1-f)*8);
      const x=lado*w*(.10 + .26*k) - px*16*k*escala;
      const y=h*(.42-.14*k) - py*9*k*escala;
      if(Math.abs(x)>w*.42)return;
      c.save();c.translate(x,y);c.scale(lado,1);c.rotate(-.29);
      const tamanho=escala*(.43+k);
      c.scale(tamanho,tamanho);
      brilho(-10,0,45,3.5,2,alfa*.88);brilho(-5,0,10,7,0,alfa);
      c.globalCompositeOperation='source-over';
      c.fillStyle='#0b1c3b'; c.strokeStyle='#b8dcff';c.lineWidth=.6;c.globalAlpha=alfa;
      c.beginPath();c.moveTo(11,0);c.lineTo(-5,-2.4);c.lineTo(-7,1.7);c.closePath();c.fill();c.stroke();
      c.restore();
    }

    function desenhar() {
      const t=tempo;
      c.clearRect(0,0,w,h); c.save(); c.globalCompositeOperation='lighter';
      c.translate(w*.5,h*.374);
      ceu(t);
      for (let j=0;j<4;j++) {
        orbita(t,j,.390,37,j*tau/4+.24,j===1?3:0);
        orbita(t,j+4,.427,51,j*tau/4+1.12,j===2?3:2);
      }
      // Reflexos das luzes das docas em cada margem.
      for(let lado of [-1,1]) {
        for(let i=0;i<7;i++) {
          const a=-.69+.246*i;
          const luminosidade=.5+.47*Math.sin(t*1.8 + 2.3*i + lado);
          brilho(lado*w*.458*Math.cos(a), h*.76*Math.sin(a),58*escala,68*escala,
                 i%3===1?3:1,.28*luminosidade);
        }
      }
      nave(t,1,.22);nave(t,-1,.68);
      const b=.5+.5*Math.sin(t*1.2);
      const sol = h*.575;
      brilho(0,sol,w*(.17+.025*b),.18*h,1,.33+b*.3);
      brilho(0,sol-h*.014,w*(.093+.012*b),.095*h,3,.17+b*.22);
      brilho(0,sol,w*.32,4*escala,0,.47+.2*b);
      if(luzCarta>.005) {
        const x=setor*w*.072;
        brilho(x,sol,w*.18,.085*h,3,luzCarta*.88);
        brilho(x*.47,sol,w*.26,6*escala,3,luzCarta);
      }
      c.restore();
    }
    const rodar = () => !saiu && !fora && !document.hidden && !reduzir.matches;
    function passo(agora) {
      if(!rodar())return;
      quadro=requestAnimationFrame(passo);
      const dt=Math.min(.08,(agora-anterior)/1000);
      if(dt<.031)return;
      anterior=agora; tempo+=dt;
      const ganho=1-Math.exp(-dt*5.2);
      px+=(alvoX-px)*ganho;py+=(alvoY-py)*ganho;
      const alvo = cartas.findIndex(el=>el.matches(':hover,:focus-visible'));
      if (alvo>=0) setor+=((alvo-1.5)-setor)*ganho;
      luzCarta+=((alvo>=0?1:0)-luzCarta)*ganho;
      desenhar();
    }
    function ajustar() {
      const arte=raiz.querySelector('.portal-arte');
      w=arte.clientWidth; h=arte.clientHeight;
      if(!w||!h)return;
      escala = Math.min(w/1536,h/864);
      const dpr=Math.min(devicePixelRatio||1,1.5,Math.sqrt(2400000/(w*h)));
      tela.width=Math.round(w*dpr);tela.height=Math.round(h*dpr);
      c.setTransform(tela.width/w,0,0,tela.height/h,0,0);
      if(!reduzir.matches)desenhar();
    }
    function sincronizar() {
      cancelAnimationFrame(quadro); quadro=0;
      if (saiu) return;
      const reduzirAgora=reduzir.matches;
      tela.hidden=reduzirAgora;
      if(rodar()){anterior=performance.now();quadro=requestAnimationFrame(passo);}
    }
    raiz.addEventListener('pointermove',e=>{
      if(e.pointerType!=='mouse'||!rodar())return;
      alvoX=e.clientX/raiz.clientWidth*2-1;alvoY=e.clientY/raiz.clientHeight*2-1;
    },opts);
    raiz.addEventListener('pointerleave',()=>{alvoX=alvoY=0;},opts);
    document.addEventListener('visibilitychange',sincronizar,opts);
    window.addEventListener('pagehide',()=>{fora=true;sincronizar();},opts);
    window.addEventListener('pageshow',()=>{fora=false;sincronizar();},opts);
    reduzir.addEventListener('change',sincronizar,opts);
    const obs=new ResizeObserver(ajustar);
    obs.observe(raiz.querySelector('.portal-arte'));ajustar();sincronizar();
    return ()=>{saiu=true;abortar.abort();obs.disconnect();cancelAnimationFrame(quadro);tela.width=tela.height=0;};
  }
  window.ForgePortal = {montar};
})();
