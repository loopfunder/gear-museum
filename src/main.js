import { Museum, countLine, credit, deskUrl, isFounding, markerLabel, readBoard, readJSON, relative, watchMuseum } from './museum-live.js';
import { mountPlayer } from './museum-player.js';
import { presence } from './museum-presence.js';
import { claimUrl, createDrawing, describe, exhibitNote, exhibitLink, selectExhibit } from './viewer.js';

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

let draw = function () {
  detailDraw?.(turns, layer.value);
};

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
  frame = animate && detailDraw && !document.hidden ? requestAnimationFrame(tick) : undefined;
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
  const marker = museum.marker(slot.id);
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
  const effort = make('p','effort', `About ${slot.effort.minutes} min`);
  const details = make('details');
  const needs = make('ul');
  for (const need of slot.needs) needs.append(make('li','',need));
  details.append(make('summary','','Requirements and effort'), needs, make('p','',slot.effort.why));
  const open = make('button', '', marker ? markerLabel(marker) : 'View plinth');
  open.addEventListener('click', () => openCard(slot.id));
  li.append(heading);
  if (slot.summary) li.append(make('p','',slot.summary));
  li.append(effort);
  if (slot.needs.length) li.append(details);
  li.append(open);
  return li;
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

const museum = new Museum();
const floor = byId('floor'), dialog = byId('plinth-card');
const plinths = new Map();
const fallback = new Map();
let slots = new Map(), built = new Map(), replay = null, cardId, previousBuilt;
let catalogueKey, slotKey, detailKey, first = true, player, markersWanted = !motionPreference.matches;
const floorCells = new Map();

function openCard(id) {
  cardId = id;
  updateCard();
  if (!dialog.open) dialog.showModal();
}
function updateCard() {
  const slot = slots.get(cardId);
  if (!slot || (replay && !replay.end)) { if (dialog.open) dialog.close(); return; }
  const marker = museum.marker(cardId);
  showText('plinth-title', slot.title);
  showText('plinth-tier', cardId.toUpperCase() + ' · ' + slot.tier);
  showText('plinth-effort', 'About ' + slot.effort.minutes + ' min');
  showText('plinth-summary', slot.summary || '');
  showText('plinth-state', markerLabel(marker));
  byId('plinth-picture').src = './' + slot.preview;
  byId('plinth-claim').hidden = Boolean(marker);
  if (marker) byId('claim-link').removeAttribute('href');
  else byId('claim-link').href = claimUrl(cardId);
}
dialog.addEventListener('close', () => { cardId = null; });

function selectPlinth(id) {
  if (built.has(id)) {
    if (replay) replay.inspection = id;
    if (location.hash !== '#' + id) location.hash = id;
    paintExhibit(built.get(id));
    focusExhibit();
  } else if (slots.has(id) && (!replay || replay.end)) openCard(id);
}
function cell(id) {
  if (floorCells.has(id)) return floorCells.get(id);
  const button = make('button','plinth');
  button.type = 'button';
  button.dataset.slot = id;
  const image = make('img'); image.alt = '';
  button.append(image, make('span','',id.toUpperCase()), make('small'));
  button.onclick = () => selectPlinth(id);
  floorCells.set(id, button);
  return button;
}
function renderFloor(machines, arrivals) {
  const ids = [...new Set([...slots.keys(), ...plinths.keys(), ...machines.keys(), ...(replay?.visible.keys() ?? [])])].sort();
  for (const [i, id] of ids.entries()) {
    const inHistory = replay && !replay.end;
    const button = cell(id), machine = built.get(id), slot = slots.get(id);
    const historic = inHistory && replay.visible.get(id);
    const marker = (!replay || replay.end) && slot && museum.marker(id);
    const state = machine ? 'built' : historic ? 'historical' : marker?.state || 'open';
    const event = museum.event(id);
    const builder = credit(historic?.handle ?? (event?.kind === 'accepted' ? event.handle : machine?.author));
    const label = machine || historic ? 'Placed by ' + builder : markerLabel(marker);
    const title = machine?.title ?? historic?.title ?? slot?.title ?? plinths.get(id)?.title ?? id;
    button.dataset.state = state;
    button.disabled = !machine && (Boolean(inHistory) || !slot);
    const src = './' + (machine?.preview ?? slot?.preview ?? 'src/seal.svg');
    if (button.firstChild.getAttribute('src') !== src) button.firstChild.src = src;
    const short = machine ? (isFounding(id, museum.board) ? 'Founding' : 'Built') : historic ? 'Former exhibit' : marker?.state === 'claimed' ? 'Claimed' :
      marker?.state === 'pending' ? 'Accepted' : marker ? 'Being checked' : inHistory ? 'Empty' : 'Open';
    if (button.children[2].textContent !== short) button.children[2].textContent = short;
    button.title = button.ariaLabel = [id.toUpperCase(), title, short === 'Empty' ? short : label].join(' · ');
    if (arrivals.has(id) && !motionPreference.matches) {
      button.classList.remove('landed');
      void button.offsetWidth;
      button.classList.add('landed');
    }
    if (floor.children[i] !== button) floor.insertBefore(button, floor.children[i] ?? null);
  }
  for (const button of [...floor.children]) if (!ids.includes(button.dataset.slot)) button.remove();
}
function strip(machines) {
  const rows = [];
  const changes = [];
  for (const id of new Set([...slots.keys(), ...machines.keys()])) {
    const m = machines.get(id), row = museum.live.get(id), event = museum.event(id);
    // Removals stay out of the public feed; a refill shows up as a normal placement.
    if (!m && !row && event?.kind === 'removed') continue;
    if (row && !m) rows.push({id, label:markerLabel(row), at:row.since});
    else if (event || m) {
      const kind = event?.kind;
      const label = m ? 'Placed by ' + credit(kind === 'accepted' ? event.handle : m.author)
        : kind === 'accepted' ? 'Awaiting publication · ' + credit(event.handle)
        : 'Reopened';
      changes.push({ id, label, at:event?.at });
    }
  }
  changes.sort((a,b) => (Date.parse(b.at) || 0) - (Date.parse(a.at) || 0));
  rows.push(...changes.slice(0, 4));
  const list = byId('now-list');
  if (!rows.length) rows.push({id:'', label:'The first plinth is waiting.'});
  const existing = new Map([...list.children].map(li => [li.dataset.key, li]));
  rows.forEach(({id,label,at}, i) => {
    const key = JSON.stringify([id,label,at]);
    const li = existing.get(key) || make('li');
    if (!li.firstChild) {
      li.dataset.key = key;
      li.append(make('span','',[id.toUpperCase(),label].filter(Boolean).join(' · ')), make('small'));
      li.lastChild.setAttribute('aria-live','off');
    }
    const age = id ? relative(at) : '';
    if (li.lastChild.textContent !== age) li.lastChild.textContent = age;
    if (list.children[i] !== li) list.insertBefore(li, list.children[i] ?? null);
    existing.delete(key);
  });
  for (const li of existing.values()) li.remove();
}

function render() {
  if (!museum.index) return;
  const source = replay && !replay.end && replay.snapshot ? replay.snapshot : museum.machines();
  const machines = new Map(source.map(m => [m.id,m]));
  const rank = { showcase: 0, standard: 1, starter: 2 };
  built = new Map([...machines].filter(([id]) => !replay || replay.end ||
    (replay.visible.has(id) && !replay.visible.get(id).removed_at)).sort((a,b) =>
      (rank[a[1].tier] ?? 3) - (rank[b[1].tier] ?? 3)));
  slots = new Map((museum.index.open_slots ?? []).map(s => [s.id,s]));
  plinths.clear();
  for (const s of slots.values()) plinths.set(s.id, s);
  for (const m of museum.index.machines) plinths.set(m.id, m);
  for (const [id, s] of fallback) {
    if ((museum.withdrawn.has(id) || !museum.index.open_slots) && !machines.has(id) && !slots.has(id)) slots.set(id,s);
  }
  const arrivals = replay ? new Set([replay.arrival]) : new Set(previousBuilt ? [...machines.keys()].filter(id=>!previousBuilt.has(id)) : []);
  if (!replay) previousBuilt = new Set(machines.keys());
  renderFloor(machines, arrivals);
  describeFocus();
  if (!replay) strip(machines);
  byId('gallery').hidden = false;
  const selected = [...slots.values()].filter(s => byId('tier-filter').value === 'all' || byId('tier-filter').value === s.tier);
  const slotVersion = JSON.stringify([museum.board?.open, selected.map(s => [s, museum.marker(s.id)])]);
  if (slotVersion !== slotKey) {
    byId('slots').replaceChildren(...selected.map(slotCard));
    const open = selected.filter(s => !museum.marker(s.id)).length;
    const tier = byId('tier-filter').value;
    showText('slot-count', tier !== 'all' ? open + ' ' + tier + (open === 1 ? ' plinth' : ' plinths') + ' shown'
      : museum.board ? museum.board.open + ' open of ' + museum.board.tickets.size + ' tickets' : '');
    slotKey = slotVersion;
  }
  byId('workshop').hidden = Boolean(replay && !replay.end);
  const entries = [...built.values()];
  const inHistory = Boolean(replay && !replay.end);
  const line = inHistory ? entries.length + (entries.length === 1 ? ' machine' : ' machines') : countLine(entries, museum.board);
  if (byId('count-line').textContent !== line) showText('count-line', line);
  byId('count-line').hidden = inHistory;
  if (byId('collection-count').textContent !== line) showText('collection-count', line);
  if (!inHistory) paintHero(entries);
  const version = JSON.stringify(entries);
  if (version !== catalogueKey) {
    cards.clear();
    byId('catalogue').replaceChildren(...entries.map(paintCard));
    catalogueKey = version;
    // New catalogue nodes need the current selection marked, even if the bench did not change.
    cards.get(activeId)?.setAttribute('aria-current', 'true');
  }
  byId('collection').hidden = !entries.length;
  status.hidden = Boolean(entries.length) || Boolean(replay);
  if (entries.length) {
    const m = (!replay?.end && built.get(replay?.inspection)) || selectExhibit(entries, location.hash);
    const key = JSON.stringify(m);
    if (detailKey !== key) { paintExhibit(m); detailKey = key; syncMotion(); }
  } else {
    byId('exhibit').hidden = true;
    detailDraw = detailKey = null;
    syncMotion();
    if (!replay) status.textContent = 'The first plinth is waiting.';
  }
  if (dialog.open) updateCard();
}

const visitors = presence((peers,count) => {
  for (const marker of floor.querySelectorAll('.visitor')) marker.remove();
  showText('people-count', count == null ? '' : count + (count === 1 ? ' person here' : ' people here'));
  for (const peer of peers) {
    const i = Math.floor(peer.y * 10) * 12 + Math.floor(peer.x * 12) + 1;
    const button = floorCells.get(peer.slot ?? 'a' + String(i).padStart(3,'0'));
    if (!button?.isConnected) continue;
    const dot = make('i','visitor');
    dot.setAttribute('aria-hidden','true');
    dot.title = peer.label;
    dot.style.left = (10 + peer.x * 12 % 1 * 80) + '%';
    dot.style.top = (10 + peer.y * 10 % 1 * 80) + '%';
    button.append(dot);
  }
});
function point(event) {
  const button = event.target.closest('[data-slot]');
  if (!button) return;
  const id = button.dataset.slot, i = Number(id.slice(1)) - 1, rect = button.getBoundingClientRect();
  const offset = (v, origin, size) => v == null ? 0.5 : Math.min(.999, Math.max(0,(v-origin)/size));
  visitors.move({ slot:id, x:(i % 12 + offset(event.clientX,rect.left,rect.width))/12,
    y:(Math.floor(i / 12) + offset(event.clientY,rect.top,rect.height))/10 });
}
floor.addEventListener('pointermove',point);
floor.addEventListener('focusin',point);
let hovered;
function describeFocus() {
  const button = hovered ?? document.activeElement?.closest('#floor .plinth');
  const text = button?.title ?? '';
  if (byId('floor-focus').textContent !== text) showText('floor-focus', text);
}
floor.addEventListener('pointerover', e => { hovered = e.target.closest('.plinth'); describeFocus(); });
floor.addEventListener('pointerleave', () => { hovered = null; describeFocus(); });
floor.addEventListener('focusin', describeFocus);
floor.addEventListener('focusout', () => queueMicrotask(describeFocus));

const watch = watchMuseum(museum, reason => {
  if (!museum.index) {
    if (reason === 'index-error') status.textContent = 'The catalogue is unavailable. The gallery will try again.';
    return;
  }
  if (first) {
    first = false;
    player.sync();
    syncServices();
    render();
    if (built.has(location.hash.slice(1))) focusExhibit();
    else if (slots.has(location.hash.slice(1)) && !player.active) openCard(location.hash.slice(1));
    else if (['#collection','#workshop'].includes(location.hash)) byId(location.hash.slice(1)).scrollIntoView();
  } else if (replay?.end) player.refresh();
  else render();
});
function syncServices() {
  const live = !player?.active && !document.hidden;
  watch(!document.hidden);
  byId('people').hidden = Boolean(player?.active);
  byId('people').setAttribute('aria-pressed', String(markersWanted));
  void visitors.enable(live && !!museum.index && markersWanted);
}
player = mountPlayer({ getMachines: () => museum.machines(), reduced: motionPreference,
  render(frame) { replay = frame; render(); },
  mode() { if (dialog.open) dialog.close(); syncServices(); }
});
byId('people').onclick = () => { markersWanted = !markersWanted; syncServices(); };
motionPreference.addEventListener('change', () => { markersWanted = !motionPreference.matches; syncServices(); });
document.addEventListener('visibilitychange',syncServices);
window.addEventListener('pagehide', () => { watch(false); void visitors.enable(false); });
window.addEventListener('pageshow',syncServices);
byId('tier-filter').onchange = render;
window.addEventListener('hashchange', () => {
  const id = location.hash.slice(1);
  if (slots.has(id) && !replay) openCard(id);
  if (built.has(id)) {
    if (replay) replay.inspection = id;
    render(); focusExhibit();
  }
});
resizer.observe(byId('machine-board'));
fetch('./src/plinths.json').then(r => r.json()).then(rows => {
  for (const row of rows) fallback.set(row.id,{ ...row, preview:'src/seal.svg', effort:{minutes:row.minutes}, needs:[] });
  render();
}).catch(() => {});
// The frontispiece shows the leading built machines turning, drawn by the same renderer as the bench.
let heroKey, heroDraws = [];
function paintHero(entries) {
  const lead = entries.slice(0, 3);
  const key = JSON.stringify(lead.map(m => m.id));
  if (key === heroKey || !lead.length) return;
  heroKey = key;
  heroDraws = [];
  byId('hero-row').replaceChildren(...lead.map(m => {
    const link = make('a', 'hero-machine');
    link.href = '#' + m.id;
    link.title = m.id.toUpperCase() + ' · ' + m.title + ' · By ' + m.author;
    const canvas = make('canvas');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', m.title + ', a working gear train by ' + m.author);
    link.append(canvas, make('span', '', m.id.toUpperCase()));
    heroDraws.push(createDrawing(canvas, m));
    return link;
  }));
  showText('hero-caption', lead.map(m => m.title).join(' · '));
  draw();
}
const drawBench = draw;
draw = function () { drawBench(); for (const paint of heroDraws) paint(turns); };
new ResizeObserver(() => { if (!animate) draw(); }).observe(byId('hero-row'));

// The desk's board is read once at page load; a refused read is retried a few times, never replaced by a local total.
(function readDeskBoard(attempt = 0) {
  readJSON(deskUrl('board'), AbortSignal.timeout(8000)).then(page => {
    const board = readBoard(page);
    if (!board) throw Error('Invalid board');
    museum.board = board;
    slotKey = null;
    render();
  }).catch(() => { if (attempt < 3) setTimeout(() => readDeskBoard(attempt + 1), 4000 * 2 ** attempt); });
})();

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
syncServices();
