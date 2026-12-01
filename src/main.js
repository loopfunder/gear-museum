import { createDrawing, describe, exhibitNote, exhibitLink, selectExhibit } from './viewer.js';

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
const cards = new Map();
const layer = byId('layer');
const status = byId('load-status');
const motion = byId('motion');
const inputTurnsPerSecond = 0.08;

function draw() {
  detailDraw?.(turns, layer.value);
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

const resizer = new ResizeObserver(() => { if (!animate) draw(); });

function paintCard(machine) {
  const item = make('li');
  const link = make('a', 'card');
  link.href = `#${machine.id}`;
  const preview = make('div', 'card-preview');
  const image = make('img');
  image.src = './' + machine.preview;
  image.alt = '';
  image.loading = 'lazy';
  preview.append(image);
  const info = make('div', 'card-info');
  const title = make('span', 'card-title', machine.title);
  const meta = make('span', 'card-meta');
  meta.append(make('span', '', `${machine.gear_count} gears`), make('span', '', `${machine.ratio} ratio`));
  info.append(title, make('span', 'card-author', `By ${machine.author}`), meta);
  link.append(preview, info);
  item.append(link);
  cards.set(machine.id, link);
  link.addEventListener('click', event => {
    if (event.button === 0 && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey
      && location.hash === link.getAttribute('href')) focusExhibit();
  });
  return item;
}

function slotCard(slot) {
  const li = make('li', 'slot-card');
  const picture = make('img');
  picture.src = './' + slot.preview;
  picture.alt = 'Suggested wheel arrangement for ' + slot.id.toUpperCase();
  picture.loading = 'lazy';
  const heading = make('div', 'slot-head');
  const info = make('div');
  info.append(make('span','slot-tier',slot.id.toUpperCase() + ' · ' + slot.tier),
    make('h3','',slot.title));
  heading.append(picture, info);
  const effort = make('p','effort', `About ${slot.effort.minutes} min · ${slot.effort.model} model`);
  const details = make('details');
  const needs = make('ul');
  for (const need of slot.needs) needs.append(make('li','',need));
  details.append(make('summary','','Requirements and effort'), needs, make('p','',slot.effort.why));
  const add = make('a','','Add this piece with your own agent');
  add.href = 'https://loopfunder.com/help-build/gear-museum';
  li.append(heading, make('p','',slot.summary), effort, details, add);
  return li;
}

function paintSlots(slots) {
  const filter = byId('tier-filter');
  const render = () => {
    const selected = slots.filter(slot => filter.value === 'all' || slot.tier === filter.value);
    byId('slots').replaceChildren(...selected.map(slotCard));
    showText('slot-count', selected.length + (selected.length === 1 ? ' open plinth' : ' open plinths'));
  };
  byId('workshop').hidden = false;
  filter.addEventListener('change', render);
  render();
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
  showText('exhibit-note', exhibitNote(machine));
  byId('gear-register').replaceChildren(...machine.gears.map((g, i) => {
    const row = make('tr');
    const role = i === machine.input ? ' · In' : i === machine.output ? ' · Out' : '';
    const label = make('th', '', String(i + 1) + role);
    label.scope = 'row';
    row.append(label, ...[g.teeth, g.layer + 1, machine.rates[i]].map(value => make('td', '', value)));
    return row;
  }));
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
    const { machines, open_slots = [] } = await response.json();
    if (!Array.isArray(machines)) throw new Error('invalid index');
    paintSlots(open_slots);
    if (location.hash === '#workshop') byId('workshop').scrollIntoView();
    if (machines.length === 0) {
      status.replaceChildren(make('strong', '', 'The first plinth is waiting.'), make('span', '', 'There are no machines on display yet. The first checked contribution will appear here.'));
      return;
    }
    const rank = { showcase: 0, standard: 1, starter: 2 };
    machines.sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3));
    byId('catalogue').append(...machines.map(paintCard));
    byId('collection').hidden = false;
    showText('collection-count', `${machines.length} ${machines.length === 1 ? 'machine' : 'machines'}`);
    status.hidden = true;
    paintExhibit(selectExhibit(machines, location.hash));
    if (cards.has(location.hash.slice(1))) focusExhibit();
    else if (location.hash === '#collection') byId('collection').scrollIntoView();
    window.addEventListener('hashchange', () => {
      if (['#collection', '#museum', '#workshop'].includes(location.hash)) return;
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
