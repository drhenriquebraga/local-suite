import { animate } from 'motion';
import { createBeamRenderer } from './beam-renderer.mjs';

const NS = 'http://www.w3.org/2000/svg';
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const finePointer = matchMedia('(hover: hover) and (pointer: fine)');
const suite = document.querySelector('#suite');
const scene = document.querySelector('#scene');
const rig = document.querySelector('#art-rig');
const drift = document.querySelector('#art-drift');
const canvas = document.querySelector('#light-canvas');
const glassLayers = document.querySelector('#glass-layers');
// Registration points and inside edges measured on local-suite-vidros-v2.png.
// Canvas, bloom and the SVG hover mask all use the artwork's 1672 × 941 space.
const panels = [
  { x: 460, y: 312, rx: 78, ry: 107, shape: 'M369 207Q370 188 385 186L546 169Q560 168 560 189L559 406Q559 422 546 427L385 465Q369 468 369 448Z' },
  { x: 605, y: 326, rx: 75, ry: 112, shape: 'M521 225Q521 204 539 201L686 181Q698 180 698 202L697 421Q697 437 683 441L539 480Q521 485 521 462Z' },
  { x: 754, y: 340, rx: 75, ry: 114, shape: 'M670 241Q670 219 688 215L830 191Q844 189 844 212L844 438Q844 455 827 459L688 495Q670 500 670 476Z' },
  { x: 914, y: 360, rx: 72, ry: 114, shape: 'M841 263Q842 241 857 237L981 203Q994 200 994 222L993 455Q993 471 977 477L858 519Q841 524 841 501Z' },
  { x: 1089, y: 373, rx: 76, ry: 116, shape: 'M1015 279Q1015 257 1032 251L1158 207Q1171 204 1171 227L1169 464Q1169 481 1153 488L1032 539Q1015 545 1015 522Z' },
  { x: 1254, y: 391, rx: 72, ry: 116, shape: 'M1195 297Q1195 274 1210 268L1306 224Q1321 220 1321 242L1319 485Q1319 500 1305 508L1211 561Q1195 568 1195 545Z' }
];

function svgElement(tag, attributes = {}) {
  const element = document.createElementNS(NS, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, String(value));
  return element;
}

function iniciar() {
  const cards = [...document.querySelectorAll('.tool-card')].slice(0, panels.length);
  const settings = { motion: true, intensity: 0.65 };
  let active = -1;
  let hovered = -1;
  let focused = -1;
  let pointerFrame = 0;
  let driftControl;
  let renderLights = () => {};
  const feedbackControls = new Map();
  const iconControls = new Map();
  const tiltControls = new Map();

  panels.forEach((panel, index) => {
    const group = svgElement('g', { class: 'ls-placa', 'data-glass': index });
    const halo = svgElement('ellipse', { cx: panel.x, cy: panel.y, rx: panel.rx * 1.35, ry: panel.ry * 1.15, fill: 'url(#pane-light)' });
    const edge = svgElement('path', { d: panel.shape, fill: '#8477ff', 'fill-opacity': '.018', stroke: '#f7dfb6', 'stroke-opacity': '.48', 'stroke-width': '1.25' });
    const ring = svgElement('ellipse', { class: 'ls-anel', cx: panel.x, cy: panel.y, rx: panel.rx * .53, ry: panel.ry * .62, fill: 'none', stroke: '#d3c5ff', 'stroke-width': '1.4', filter: 'url(#soft-light)' });
    const clip = svgElement('clipPath', { id: `ls-pane-${index}` });
    clip.append(svgElement('path', { d: panel.shape }));
    halo.setAttribute('clip-path', `url(#ls-pane-${index})`);
    ring.setAttribute('clip-path', `url(#ls-pane-${index})`);
    group.append(clip, halo, edge, ring);
    glassLayers.append(group);
  });
  const feedback = [...glassLayers.children];

  function nameOf(index) {
    const label = cards[index] && cards[index].querySelector('.tool-name');
    return label ? label.textContent.trim() : '';
  }
  function motionAllowed() { return settings.motion && !reduced.matches; }
  function stopControl(map, key) { map.get(key)?.stop(); map.delete(key); }
  function selectTool(index) {
    if (active === index) return;
    active = index;
    scene.dataset.activeTool = index < 0 ? '' : nameOf(index);
    cards.forEach((card, i) => {
      const selected = index === i;
      card.dataset.active = String(selected);
      stopControl(feedbackControls, i);
      stopControl(iconControls, i);
      const icon = card.querySelector('.tool-icon');
      const ring = feedback[i].querySelector('.ls-anel');
      ring.getAnimations().forEach(animation => animation.cancel());
      ring.style.opacity = '0';
      if (!motionAllowed() || hovered < 0) {
        feedback[i].style.opacity = selected ? '.72' : '0';
        if (icon) icon.style.transform = 'translateY(0px) rotate(0deg) scale(1)';
        return;
      }
      feedbackControls.set(i, animate(feedback[i], { opacity: selected ? .88 : 0 }, { duration: .2, ease: [.23, 1, .32, 1] }));
      const turn = [0, -2, 5, -1, -4, 2][i];
      if (icon) iconControls.set(i, animate(icon, { transform: selected ? `translateY(-2px) rotate(${turn}deg) scale(1.045)` : 'translateY(0px) rotate(0deg) scale(1)' }, { type: 'spring', duration: .5, bounce: .2 }));
      if (selected) {
        ring.animate([
          { opacity: 0, transform: 'scale(.96)' },
          { opacity: .7, transform: 'scale(1.08)', offset: .42 },
          { opacity: 0, transform: 'scale(1.25)' }
        ], { duration: 650, easing: 'ease-out' });
      }
    });
    renderLights();
  }

  function updateSelection() { selectTool(hovered >= 0 ? hovered : focused); }
  cards.forEach((card, index) => {
    card.addEventListener('pointerenter', event => {
      if (event.pointerType === 'touch' || !finePointer.matches) return;
      hovered = index;
      updateSelection();
    });
    card.addEventListener('pointerleave', () => {
      hovered = -1;
      card.style.setProperty('--mx', '50%');
      card.style.setProperty('--my', '20%');
      stopControl(tiltControls, index);
      if (motionAllowed()) tiltControls.set(index, animate(card, { transform: 'perspective(900px) rotateX(0deg) rotateY(0deg) translateY(0px)' }, { type: 'spring', duration: .5, bounce: .2 }));
      else card.style.transform = 'none';
      updateSelection();
    });
    card.addEventListener('pointermove', event => {
      if (!finePointer.matches || !motionAllowed() || event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
      card.style.setProperty('--mx', `${(x * 100).toFixed(1)}%`);
      card.style.setProperty('--my', `${(y * 100).toFixed(1)}%`);
      stopControl(tiltControls, index);
      tiltControls.set(index, animate(card, { transform: `perspective(900px) rotateX(${((.5 - y) * 3).toFixed(2)}deg) rotateY(${((x - .5) * 3).toFixed(2)}deg) translateY(-3px)` }, { type: 'spring', duration: .5, bounce: .2 }));
    });
    card.addEventListener('focus', () => { focused = index; updateSelection(); });
    card.addEventListener('blur', () => { focused = -1; updateSelection(); });
  });

  function fitArt() {
    const bounds = scene.getBoundingClientRect();
    const mobile = bounds.width <= 800;
    const heroFraction = mobile ? .35 : .49;
    const scale = Math.min(bounds.width * (mobile ? 1.5 : 1) / 1672, bounds.height * heroFraction / 460);
    rig.style.width = `${1672 * scale}px`;
    rig.style.height = `${941 * scale}px`;
    rig.style.top = `${bounds.height * (.16 + heroFraction / 2) - 380 * scale}px`;
    renderLights();
  }
  drift.style.transform = 'translate(0px,0px)';
  new ResizeObserver(fitArt).observe(scene);
  fitArt();

  suite.addEventListener('pointermove', event => {
    if (!finePointer.matches || !motionAllowed() || event.pointerType === 'touch') return;
    cancelAnimationFrame(pointerFrame);
    pointerFrame = requestAnimationFrame(() => {
      const x = (event.clientX / innerWidth - .5) * 5;
      const y = (event.clientY / innerHeight - .5) * 3;
      driftControl?.stop();
      driftControl = animate(drift, { transform: `translate(${x.toFixed(2)}px,${y.toFixed(2)}px)` }, { type: 'spring', duration: .5, bounce: .2 });
    });
  });
  suite.addEventListener('pointerleave', () => {
    driftControl?.stop();
    if (motionAllowed()) driftControl = animate(drift, { transform: 'translate(0px,0px)' }, { type: 'spring', duration: .5, bounce: .2 });
  });

  function applyMotionPreference() {
    if (!motionAllowed()) {
      driftControl?.stop();
      cancelAnimationFrame(pointerFrame);
      drift.style.transform = 'translate(0px,0px)';
      for (const [index] of tiltControls) stopControl(tiltControls, index);
      cards.forEach(card => { card.style.transform = 'none'; });
    }
    const selection = active;
    active = -2;
    selectTool(selection);
    renderLights();
  }
  reduced.addEventListener('change', applyMotionPreference);

  renderLights = createBeamRenderer({ canvas, scene, rig, panels, settings, getActive: () => active, motionAllowed, dialogs: [] });

  applyMotionPreference();
}

if (suite && scene && rig && drift && canvas && glassLayers) iniciar();
