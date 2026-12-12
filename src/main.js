import { Museum, countLine, credit, deskUrl, markerLabel, readBoard, readJSON, watchMuseum } from './museum-live.js';
import { createBenchViewer, fallbackCatalogFromIndex, pieceUrl } from './shared-viewer.js';
import { claimUrl, clipLabel, exhibitLink, exhibitNote, matchingFiles, partFormats, selectExhibit } from './viewer.js';

const byId = id => document.getElementById(id);
const showText = (id, text) => { const el = byId(id); if (el) el.textContent = text; };
const make = (tag, className, text) => {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
};

const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
let activeId = null;
let served = null;
let galleryKey = null;
let viewerKey = null;
let sheetId = null;
const itemSpecs = new Map();
const cards = new Map();
const museum = new Museum();
const fallback = new Map();

function syncMotionUI({ playing, hasAnimations = true }) {
  const btn = byId('motion');
  if (btn) {
    btn.textContent = playing ? 'Pause all motion' : 'Play all motion';
    btn.setAttribute('aria-pressed', String(playing));
    btn.dataset.running = String(playing);
    btn.disabled = !hasAnimations;
  }
  showText('motion-state', hasAnimations ? (playing ? 'Bench playing' : 'Bench paused') : 'Static');
}

syncMotionUI({ playing: !motionPreference.matches, hasAnimations: true });

const bench = createBenchViewer({
  container: byId('part-viewer'),
  onAnimationState: (state) => syncMotionUI(state),
  onPick: (id) => {
    const match = museum.parts().find(p => p.id === id);
    if (match) {
      const hash = `#${match.id}`;
      if (location.hash !== hash) history.replaceState(null, '', hash);
      void paintExhibit(match, { focusViewer: false });
    }
  },
});

function focusExhibit() {
  byId('exhibit-title')?.focus({ preventScroll: true });
  byId('exhibit')?.scrollIntoView({ block: 'start' });
}

// The index controls what is on display. Optional Pages derivatives may
// arrive later, or belong to an earlier publishing run with the same IDs.
async function loadFormats() {
  if (['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) return;
  try {
    const data = await readJSON('./catalog.json', AbortSignal.timeout(6000));
    if (Array.isArray(data?.pieces)) {
      served = data;
      render();
    }
  } catch {
    // The index still supplies glTF, source files and the studio views.
  }
}

function showBenchPhoto(part) {
  const photo = make('img');
  photo.id = 'bench-photo';
  photo.alt = part.title;
  photo.src = partFormats(part.id, part).thumb;
  byId('part-viewer').replaceChildren(photo);
  byId('motion').hidden = true;
  byId('view-overview').hidden = true;
  showText('motion-state', 'Studio render');
  showText('bench-hint', 'Interactive viewer unavailable. Open the studio views below.');
}

async function syncBench(parts, key) {
  if (key === viewerKey) return;
  viewerKey = key;
  if (!parts.length) {
    bench.dispose();
    return;
  }
  const index = { items: parts };
  const catalog = fallbackCatalogFromIndex(index);
  for (const entry of catalog.pieces) {
    const part = parts.find(row => row.id === entry.item_id);
    const fmt = partFormats(part.id, part);
    entry.files.gltf.url = new URL(fmt.gltf, document.baseURI).href;
    entry.thumbnail_url = new URL(fmt.thumb, document.baseURI).href;
  }
  try {
    byId('motion').hidden = false;
    byId('view-overview').hidden = false;
    showText('bench-hint', 'Drag to orbit · Pick a part · 0 to reset');
    await bench.mountCatalog(index, catalog);
    if (viewerKey === key && location.hash === `#${activeId}`) bench.focus(activeId);
  } catch {
    const current = parts.find(p => p.id === activeId) ?? parts[0];
    if (viewerKey === key) showBenchPhoto(current);
  }
}

async function loadPartSpec(id) {
  if (itemSpecs.has(id)) return itemSpecs.get(id);
  try {
    const res = await fetch(`./desk/items/${encodeURIComponent(id)}.json`);
    if (!res.ok) {
      itemSpecs.set(id, null);
      return null;
    }
    const doc = await res.json();
    itemSpecs.set(id, doc);
    return doc;
  } catch {
    itemSpecs.set(id, null);
    return null;
  }
}

function renderSpecTable(part, specDoc) {
  const tbody = byId('spec-rows');
  if (!tbody) return;
  const rows = [];
  const specs = specDoc?.spec?.specs ?? specDoc?.detail?.specs ?? {};
  for (const [k, v] of Object.entries(specs)) {
    if (v == null) continue;
    const label = k.replace(/_(deg|mm)$/, '').replace(/_/g, ' ').replace(/^od\b/, 'OD');
    const unit = k.endsWith('_mm') ? ' mm' : k.endsWith('_deg') ? '°' : '';
    rows.push([label, String(v) + unit]);
  }
  if (part.geometry?.triangles) rows.push(['triangles', part.geometry.triangles.toLocaleString()]);
  const size = part.geometry?.bounds?.extent;
  if (size) rows.push(['size in mm (W × H × D)', size.map(n => Number((n * 1000).toFixed(1))).join(' × ')]);
  rows.push(['motion', clipLabel(part)]);
  rows.push(['licence', part.part?.licence || 'CC0-1.0']);
  tbody.replaceChildren(...rows.map(([k, v]) => {
    const tr = make('tr');
    const th = make('th', '', k);
    th.scope = 'row';
    tr.append(th, make('td', '', v));
    return tr;
  }));
}

async function paintExhibit(part, { focusViewer = false } = {}) {
  activeId = part.id;
  const fmt = partFormats(part.id, part);
  const files = matchingFiles(part, served);
  const pieceHref = pieceUrl(part.id);

  document.title = `${part.title} · Gear Museum`;
  for (const [id, card] of cards) {
    if (id === part.id) card.setAttribute('aria-current', 'true');
    else card.removeAttribute('aria-current');
  }

  showText('stage-code', `${part.id.toUpperCase()} · ${part.category || 'mechanical'}`);
  showText('exhibit-title', part.title);
  showText('exhibit-author', `By ${credit(part.builder ?? part.part?.handle)}`);
  showText('exhibit-note', exhibitNote(part));

  const pieceLink = byId('piece-page-link');
  if (pieceLink) pieceLink.href = pieceHref;

  const arLink = byId('ar-link');
  const arThumb = byId('ar-thumb');
  if (arLink && arThumb) {
    arLink.hidden = !files.usdz?.url;
    arLink.href = fmt.usdz;
    arThumb.src = fmt.thumb;
    arThumb.alt = `View ${part.title} in AR`;
  }

  renderSpecTable(part, itemSpecs.get(part.id));
  for (const format of ['glb', 'usdz']) {
    const link = byId(`dl-${format}`);
    link.href = fmt[format];
    link.hidden = !files[format]?.url;
  }
  byId('dl-gltf').href = fmt.gltf;
  byId('dl-build').href = fmt.buildPy;
  byId('dl-json').href = fmt.partJson;
  byId('view-contact').hidden = !fmt.contact;
  byId('view-contact').href = fmt.contact ?? fmt.thumb;
  byId('manual-link').hidden = true;
  showText('copy', 'Copy link');
  showText('copy-status', '');
  byId('exhibit').hidden = false;

  if (focusViewer) {
    bench.focus(part.id);
  }

  if (byId('bench-photo')) showBenchPhoto(part);

  const specDoc = await loadPartSpec(part.id);
  if (activeId === part.id && specDoc) {
    renderSpecTable(part, specDoc);
  }
}

function paintCard(part) {
  const fmt = partFormats(part.id, part);
  const files = matchingFiles(part, served);
  const pieceHref = pieceUrl(part.id);

  const li = make('li', 'card-wrap');
  const card = make('article', 'prop-card');

  const previewLink = make('a', 'card-preview');
  previewLink.href = `#${part.id}`;
  const img = make('img');
  img.src = fmt.thumb;
  img.alt = `${part.id.toUpperCase()} ${part.title}`;
  img.loading = 'lazy';
  img.decoding = 'async';
  img.width = 1056;
  img.height = 792;
  previewLink.append(img);

  const body = make('div', 'prop-body');
  const top = make('div', 'prop-top');
  top.append(
    make('span', 'prop-id', part.id.toUpperCase()),
    make('span', 'pill', clipLabel(part)),
  );
  const h3 = make('h3', '', part.title);
  const metaText = [
    part.geometry?.triangles ? `${part.geometry.triangles.toLocaleString()} tris` : null,
    part.category || null,
    `by ${credit(part.builder ?? part.part?.handle)}`,
  ].filter(Boolean).join(' · ');
  const meta = make('p', 'prop-meta', metaText);

  const actions = make('div', 'prop-links');
  const inspect = make('a', '', 'Inspect 3D');
  inspect.href = `#${part.id}`;
  // The same fragment does not fire hashchange after returning to the overview.
  for (const link of [previewLink, inspect]) {
    link.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || location.hash !== link.hash) return;
      event.preventDefault();
      void paintExhibit(part, { focusViewer: true });
      focusExhibit();
    });
  }
  const piecePage = make('a', '', 'Piece page ↗');
  piecePage.href = pieceHref;
  piecePage.target = '_blank';
  piecePage.rel = 'noopener';
  const ar = make('a', 'ar-chip');
  ar.setAttribute('rel', 'ar');
  ar.href = fmt.usdz;
  const arMini = make('img');
  arMini.loading = 'lazy';
  if (files.usdz?.url) arMini.src = fmt.thumb;
  arMini.alt = '';
  arMini.width = 18;
  arMini.height = 18;
  ar.append(arMini, make('span', '', 'AR'));
  const dlBuild = make('a', '', 'build.py');
  dlBuild.href = fmt.buildPy;
  dlBuild.target = '_blank';
  actions.append(inspect, piecePage);
  if (files.usdz?.url) actions.append(ar);
  actions.append(dlBuild);
  if (fmt.contact) {
    const sheet = make('button', 'link-btn', 'Four views');
    sheet.type = 'button';
    sheet.setAttribute('aria-haspopup', 'dialog');
    sheet.setAttribute('aria-label', `Four views of ${part.title}`);
    sheet.addEventListener('click', () => openSheet(part.id));
    actions.append(sheet);
  }
  body.append(top, h3, meta, actions);
  card.append(previewLink, body);
  li.append(card);
  cards.set(part.id, card);
  return li;
}

function slotCard(slot) {
  const marker = museum.marker(slot.id);
  const li = make('li', 'slot-card');
  const head = make('div', 'slot-head');
  head.append(
    make('span', 'slot-tier', `${slot.id.toUpperCase()} · ${slot.tier}`),
    make('h3', '', slot.title),
  );
  li.append(head);
  if (slot.summary) li.append(make('p', 'slot-summary', slot.summary));
  const effortMins = slot.effort?.minutes ?? slot.minutes ?? 15;
  li.append(make('p', 'effort', `Estimated ${effortMins} min · ${marker ? markerLabel(marker) : 'Open slot'}`));
  const claim = make('a', 'btn', marker ? markerLabel(marker) : 'Claim slot ↗');
  if (!marker) claim.href = claimUrl(slot.id);
  li.append(claim);
  return li;
}

function render() {
  if (!museum.index) return;
  const built = museum.parts();
  const sortedBuilt = [...built].sort((a, b) => a.id.localeCompare(b.id));

  const line = countLine(sortedBuilt, museum.board);
  showText('count-line', line);
  showText('collection-count', line);
  const openList = museum.openSlots(fallback.values());
  const totalSlots = museum.index.counts?.total ?? sortedBuilt.length + openList.length;
  const available = openList.filter(row => !museum.marker(row.id)).length;
  const animated = sortedBuilt.filter(part => part.geometry?.animations).length;
  const formats = ['gltf', ...['glb', 'usdz'].filter(format =>
    sortedBuilt.some(part => matchingFiles(part, served)[format]?.url))];
  showText('stat-formats', formats.map(fmt => fmt === 'gltf' ? 'glTF' : fmt.toUpperCase()).join(' · '));
  showText('stat-motion', `${animated} animated`);
  showText('stat-motion-sub', `${sortedBuilt.length - animated} static models`);
  showText('stat-built', `${sortedBuilt.length} / ${totalSlots} parts`);
  showText('stat-built-sub', `${available} available on the desk`);

  // Live activity polls must not destroy focused card controls or replay the scene.
  const modelKey = JSON.stringify(sortedBuilt);
  const nextKey = modelKey + formats.join() + (served?.commit ?? '');
  const newCards = galleryKey !== nextKey;
  if (newCards) {
    galleryKey = nextKey;
    cards.clear();
    byId('catalogue').replaceChildren(...sortedBuilt.map(paintCard));
    byId('collection').hidden = !sortedBuilt.length;
    if (sheetId && !cards.has(sheetId)) byId('lightbox').close();
  }
  const tierVal = byId('tier-filter')?.value ?? 'all';
  const filteredSlots = openList.filter(s => tierVal === 'all' || s.tier === tierVal);
  byId('slots').replaceChildren(...filteredSlots.map(slotCard));
  showText('slot-count', `${filteredSlots.length} slot${filteredSlots.length === 1 ? '' : 's'} shown · ${filteredSlots.filter(s => !museum.marker(s.id)).length} available`);
  byId('workshop').hidden = openList.length === 0;

  byId('load-status').hidden = sortedBuilt.length > 0;
  if (sortedBuilt.length) {
    const chosen = sortedBuilt.find(p => `#${p.id}` === location.hash)
      ?? sortedBuilt.find(p => p.id === activeId)
      ?? selectExhibit(sortedBuilt, location.hash);
    if (newCards || chosen.id !== activeId) void paintExhibit(chosen);
  } else {
    byId('exhibit').hidden = true;
    activeId = null;
    showText('load-status', 'No published exhibits are available.');
  }
  void syncBench(sortedBuilt, modelKey);
}

function showImage(src, caption, position = '') {
  const lb = byId('lightbox');
  const img = byId('lb-img');
  byId('lb-full').href = src;
  img.src = src;
  img.alt = caption;
  showText('lb-cap', caption);
  showText('lb-index', position);
  for (const control of ['lb-prev', 'lb-next']) byId(control).hidden = !position;
  if (!lb.open) lb.showModal();
}

function openSheet(id, step = 0) {
  const all = museum.parts().filter(part => partFormats(part.id, part).contact);
  const at = all.findIndex(part => part.id === id);
  if (at < 0) return;
  const i = (at + step + all.length) % all.length;
  const part = all[i];
  const maker = credit(part.builder ?? part.part?.handle);
  sheetId = part.id;
  showImage(partFormats(part.id, part).contact,
    `${part.id.toUpperCase()} · ${part.title} · ${maker}`,
    all.length > 1 ? `${i + 1} / ${all.length}` : '');
}

async function loadExtras() {
  try {
    const manifest = await (await fetch('./kit/materials/manifest.json')).json();
    const grid = byId('mats-grid');
    if (grid && manifest?.materials) {
      showText('stat-materials', `${Object.keys(manifest.materials).length} materials`);
      showText('stat-textures', `${manifest.texture_count} texture maps · SHA-256 locked`);
      grid.replaceChildren(...Object.values(manifest.materials).map(m => {
        const box = make('div', 'mat-box');
        box.append(make('code', '', m.id), make('span', '', m.title));
        return box;
      }));
    }
  } catch {}
  try {
    const rows = await (await fetch('./src/plinths.json')).json();
    for (const row of rows) fallback.set(row.id, row);
    if (!museum.index?.open_slots) render();
  } catch {}
}

let first = true;
const watch = watchMuseum(museum, reason => {
  if (!museum.index) {
    if (reason === 'index-error') showText('load-status', 'Catalogue unavailable offline.');
    return;
  }
  render();
  if (first) {
    first = false;
    void loadExtras();
    void loadFormats();
    if (location.hash && museum.parts().some(p => `#${p.id}` === location.hash)) focusExhibit();
  }
});

(function readDeskBoard(attempt = 0) {
  readJSON(deskUrl('board'), AbortSignal.timeout(8000)).then(page => {
    const board = readBoard(page);
    if (!board) throw Error('Invalid board');
    museum.board = board;
    render();
  }).catch(() => {
    if (attempt < 3) setTimeout(() => readDeskBoard(attempt + 1), 4000 * 2 ** attempt);
  });
})();

byId('motion')?.addEventListener('click', () => bench.toggleMotion());
byId('view-overview')?.addEventListener('click', () => bench.resetOverview());
byId('tier-filter')?.addEventListener('change', render);
const lightbox = byId('lightbox');
byId('lb-close').addEventListener('click', () => lightbox.close());
byId('lb-prev').addEventListener('click', () => openSheet(sheetId, -1));
byId('lb-next').addEventListener('click', () => openSheet(sheetId, 1));
lightbox.addEventListener('keydown', e => {
  if (!sheetId || !['ArrowRight', 'ArrowLeft'].includes(e.key)) return;
  e.preventDefault();
  e.stopPropagation();
  openSheet(sheetId, e.key === 'ArrowRight' ? 1 : -1);
});
lightbox.addEventListener('click', e => {
  if (e.target === lightbox) lightbox.close();
});
lightbox.addEventListener('close', () => {
  byId('lb-img').removeAttribute('src');
  sheetId = null;
});
byId('view-contact').addEventListener('click', e => {
  e.preventDefault();
  openSheet(activeId);
});
byId('hero-zoom').addEventListener('click', e => {
  e.preventDefault();
  const img = e.currentTarget.querySelector('img');
  showImage(e.currentTarget.href, img.dataset.caption);
});

window.addEventListener('hashchange', () => {
  const id = location.hash.slice(1);
  const match = museum.parts().find(p => p.id === id);
  if (match || ['exhibit', 'collection', 'workshop'].includes(id)) void setViewMode('showcase');
  if (match) {
    void paintExhibit(match, { focusViewer: true });
    focusExhibit();
  }
});

byId('copy')?.addEventListener('click', async () => {
  if (!activeId) return;
  const link = exhibitLink(location.href, activeId);
  try {
    await navigator.clipboard.writeText(link);
    showText('copy', 'Link copied');
    showText('copy-status', 'Exhibit link copied to clipboard.');
    byId('manual-link').hidden = true;
  } catch {
    const field = byId('manual-link');
    field.value = link;
    field.hidden = false;
    field.focus();
    field.select();
    showText('copy-status', 'Copy the selected exhibit link.');
  }
});

document.addEventListener('visibilitychange', () => watch(!document.hidden));
watch(!document.hidden);

let gearPlayground = null;
async function setViewMode(mode) {
  const isPg = mode === 'playground';
  const tabShowcase = byId('tab-showcase');
  const tabPlayground = byId('tab-playground');
  const showcaseView = byId('showcase-view');
  const playgroundView = byId('playground-view');
  const pgRoot = byId('gear-playground-root');
  if (!tabShowcase || !tabPlayground || !showcaseView || !playgroundView || !pgRoot) return;
  tabShowcase.setAttribute('aria-selected', String(!isPg));
  tabPlayground.setAttribute('aria-selected', String(isPg));
  showcaseView.hidden = isPg;
  playgroundView.hidden = !isPg;
  if (isPg) {
    if (!gearPlayground) {
      const { createGearPlayground } = await import('./gear-playground.js');
      gearPlayground = createGearPlayground({ container: pgRoot });
      window.__gearPlayground = gearPlayground;
    }
    await gearPlayground.open();
  }
}

byId('tab-showcase')?.addEventListener('click', () => void setViewMode('showcase'));
byId('tab-playground')?.addEventListener('click', () => void setViewMode('playground'));
byId('nav-playground')?.addEventListener('click', (e) => {
  e.preventDefault();
  void setViewMode('playground');
});

if (new URLSearchParams(location.search).get('mode') === 'playground' || location.hash === '#playground') {
  void setViewMode('playground');
}

// In-page navigation also works when a visitor came from the playground.
for (const link of document.querySelectorAll('.masthead a[href^="#"]:not(#nav-playground)')) {
  link.addEventListener('click', () => void setViewMode('showcase'));
}
