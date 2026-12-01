import { createDrawing, describe, selectExhibit } from './viewer.js';

const byId = id => document.getElementById(id);
const showText = (id, text) => { byId(id).textContent = text; };
const make = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};

const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
let animate = !motionPreference.matches;
let turns = 0;
let lastTick;
let frame;
let detailDraw;
const previewDraws = new Map();
const visible = new Set();
const cards = new Map();
const layer = byId('layer');
const status = byId('load-status');
const motion = byId('motion');
const inputTurnsPerSecond = 0.08;

function draw() {
  detailDraw?.(turns, layer.value);
  for (const preview of visible) previewDraws.get(preview)?.(turns);
}

function tick(now) {
  if (lastTick !== undefined) turns += (now - lastTick) * inputTurnsPerSecond / 1000;
  lastTick = now;
  draw();
  frame = requestAnimationFrame(tick);
}

function syncMotion() {
  motion.textContent = animate ? 'Pause motion' : 'Play motion';
  if (frame !== undefined) cancelAnimationFrame(frame);
  lastTick = undefined;
  frame = animate && !document.hidden ? requestAnimationFrame(tick) : undefined;
  draw();
}

const observer = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (entry.isIntersecting) visible.add(entry.target);
    else visible.delete(entry.target);
  }
  if (!animate) draw();
});
const resizer = new ResizeObserver(() => { if (!animate) draw(); });

function paintCard(machine) {
  const item = make('li');
  const link = make('a', 'card');
  link.href = `#${machine.id}`;
  const preview = make('div', 'card-preview');
  const canvas = make('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  preview.append(canvas);
  const info = make('div', 'card-info');
  const title = make('span', 'card-title', machine.title);
  const meta = make('span', 'card-meta');
  meta.append(make('span', '', `By ${machine.author}`), make('span', '', `${machine.gear_count} gears · ${machine.ratio}`));
  info.append(title, meta);
  link.append(preview, info);
  item.append(link);
  cards.set(machine.id, link);
  previewDraws.set(canvas, createDrawing(canvas, machine));
  observer.observe(canvas);
  resizer.observe(canvas);
  link.addEventListener('click', event => {
    if (event.button === 0 && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey
      && location.hash === link.getAttribute('href')) focusExhibit();
  });
  return item;
}

function focusExhibit() {
  byId('exhibit-title').focus({ preventScroll: true });
  byId('exhibit').scrollIntoView({ block: 'start' });
}

function paintExhibit(machine) {
  for (const [id, card] of cards) {
    if (id === machine.id) card.setAttribute('aria-current', 'true');
    else card.removeAttribute('aria-current');
  }
  showText('stage-code', `Plinth ${machine.id.toUpperCase()}`);
  showText('exhibit-title', machine.title);
  showText('exhibit-author', `By ${machine.author}`);
  showText('exhibit-ratio', machine.ratio.replace('-', '−').replace('/', ' : '));
  showText('exhibit-direction', machine.ratio.startsWith('-') ? 'Opposite direction' : 'Same direction');
  showText('exhibit-gears', machine.gear_count);
  showText('exhibit-axles', machine.axle_count);
  showText('exhibit-meshes', machine.mesh_count);
  showText('exhibit-footprint', `${machine.width} × ${machine.height}`);
  showText('machine-description', describe(machine));
  const levels = new Set(machine.gears.map(g => g.layer));
  layer.disabled = levels.size === 1;
  layer.value = layer.disabled ? String(machine.gears[0].layer) : 'both';
  byId('exhibit').hidden = false;
  detailDraw = createDrawing(byId('machine-board'), machine, { labels: true });
  draw();
}

async function load() {
  try {
    const response = await fetch('./machines/index.json');
    if (!response.ok) throw new Error('missing index');
    const { machines } = await response.json();
    if (!Array.isArray(machines)) throw new Error('invalid index');
    if (machines.length === 0) {
      status.textContent = 'The collection is empty.';
      return;
    }
    byId('catalogue').append(...machines.map(paintCard));
    showText('collection-count', `${machines.length} ${machines.length === 1 ? 'machine' : 'machines'}`);
    status.hidden = true;
    paintExhibit(selectExhibit(machines, location.hash));
    if (cards.has(location.hash.slice(1))) focusExhibit();
    window.addEventListener('hashchange', () => {
      if (location.hash === '#collection') return;
      paintExhibit(selectExhibit(machines, location.hash));
      if (cards.has(location.hash.slice(1))) focusExhibit();
    });
    resizer.observe(byId('machine-board'));
    syncMotion();
  } catch {
    status.hidden = false;
    status.textContent = 'The collection could not be loaded. Reload the page to try again.';
  }
}

motion.addEventListener('click', () => { animate = !animate; syncMotion(); });
motionPreference.addEventListener('change', () => { animate = !motionPreference.matches; syncMotion(); });
document.addEventListener('visibilitychange', syncMotion);
byId('reset').addEventListener('click', () => { turns = 0; lastTick = undefined; draw(); });
layer.addEventListener('change', draw);
load();
