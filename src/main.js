import { createDrawing, describe, exhibitLink, selectExhibit } from './viewer.js';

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
let activeId;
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
  showText('motion-state', animate ? 'Running' : 'At rest');
  motion.dataset.running = String(animate);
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
  preview.append(canvas, make('span', 'card-code', machine.id.toUpperCase()));
  const info = make('div', 'card-info');
  const title = make('span', 'card-title', machine.title);
  const meta = make('span', 'card-meta');
  meta.append(make('span', '', `${machine.gear_count} gears`), make('span', '', `${machine.ratio} ratio`));
  info.append(title, make('span', 'card-author', `By ${machine.author}`), meta);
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
  activeId = machine.id;
  byId('record').href = `./machines/${activeId}.json`;
  byId('manual-link').hidden = true;
  showText('copy', 'Copy link');
  showText('copy-status', '');
  document.title = `${machine.title} · Gear Museum`;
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
      status.replaceChildren(make('strong', '', 'The first plinth is waiting.'), make('span', '', 'There are no machines on display yet. The first checked contribution will appear here.'));
      return;
    }
    byId('catalogue').append(...machines.map(paintCard));
    byId('collection').hidden = false;
    showText('collection-count', `${machines.length} ${machines.length === 1 ? 'machine' : 'machines'}`);
    status.hidden = true;
    paintExhibit(selectExhibit(machines, location.hash));
    if (cards.has(location.hash.slice(1))) focusExhibit();
    else if (location.hash === '#collection') byId('collection').scrollIntoView();
    window.addEventListener('hashchange', () => {
      if (location.hash === '#collection' || location.hash === '#museum') return;
      paintExhibit(selectExhibit(machines, location.hash));
      if (cards.has(location.hash.slice(1))) focusExhibit();
    });
    resizer.observe(byId('machine-board'));
    syncMotion();
  } catch {
    status.hidden = false;
    const retry = make('button', '', 'Try again');
    retry.addEventListener('click', () => location.reload());
    status.replaceChildren(make('strong', '', 'The bench is unavailable.'), make('span', '', 'We could not read the catalogue.'), retry);
  }
}

motion.addEventListener('click', () => { animate = !animate; syncMotion(); });
motionPreference.addEventListener('change', () => { animate = !motionPreference.matches; syncMotion(); });
document.addEventListener('visibilitychange', syncMotion);
byId('reset').addEventListener('click', () => { turns = 0; lastTick = undefined; draw(); });
layer.addEventListener('change', draw);
byId('copy').addEventListener('click', async () => {
  const id = activeId;
  const link = exhibitLink(location.href, id);
  try {
    await navigator.clipboard.writeText(link);
    if (activeId !== id) return;
    showText('copy', 'Link copied');
    showText('copy-status', 'Exhibit link copied to clipboard.');
    byId('manual-link').hidden = true;
  } catch {
    if (activeId !== id) return;
    const field = byId('manual-link');
    field.value = link;
    field.hidden = false;
    field.focus();
    field.select();
    showText('copy-status', 'Automatic copying is unavailable. Copy the selected exhibit link.');
  }
});
load();
