import { Museum, countLine, credit, deskUrl, markerLabel, readBoard, readJSON, watchMuseum } from './museum-live.js';
import { CATALOG_URL, createBenchViewer, pieceUrl } from './shared-viewer.js';
import { claimUrl, exhibitLink, exhibitNote, partFormats, selectExhibit } from './viewer.js';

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
let liveCatalogDoc = null;
let viewerMounted = false;
let viewerMounting = false;
const itemSpecs = new Map();
const cards = new Map();
const museum = new Museum();
const fallback = new Map();

function syncMotionUI({ playing, hasAnimations = true }) {
  const btn = byId('motion');
  if (btn) {
    btn.textContent = playing ? 'Pause motion' : 'Play motion';
    btn.setAttribute('aria-pressed', String(playing));
    btn.dataset.running = String(playing);
    btn.disabled = !hasAnimations;
  }
  showText('motion-state', playing ? 'Animated' : 'Paused');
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

async function fetchLiveCatalog() {
  try {
    const res = await fetch(CATALOG_URL, { credentials: 'omit' });
    if (!res.ok) return null;
    const doc = await res.json();
    return Array.isArray(doc?.pieces) ? doc : null;
  } catch {
    return null;
  }
}

async function ensureViewerMounted() {
  if (viewerMounted || viewerMounting || !museum.index) return;
  viewerMounting = true;
  try {
    if (!liveCatalogDoc) liveCatalogDoc = await fetchLiveCatalog();
    await bench.mountCatalog(museum.index, liveCatalogDoc);
    viewerMounted = true;
  } finally {
    viewerMounting = false;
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

function renderSpecTable(part, specDoc, catPiece) {
  const tbody = byId('spec-rows');
  if (!tbody) return;
  const rows = [];
  const specs = specDoc?.spec?.specs ?? specDoc?.detail?.specs ?? {};
  for (const [k, v] of Object.entries(specs)) {
    if (v != null) rows.push([k.replace(/_/g, ' '), String(v)]);
  }
  if (part.geometry?.triangles) rows.push(['triangles', part.geometry.triangles.toLocaleString()]);
  if (catPiece?.size_m) rows.push(['size (m)', catPiece.size_m.map(n => Number(n).toFixed(3)).join(' × ')]);
  rows.push(['animation', part.geometry?.animations > 0 ? `${part.geometry.animations} kinematic clip` : 'static']);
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
  const fmt = partFormats(part.id);
  const catPiece = liveCatalogDoc?.pieces?.find(p => (p.item_id || p.id) === part.id);
  const pieceHref = catPiece?.piece_url || pieceUrl(part.id);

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
    arLink.href = catPiece?.files?.usdz?.url || fmt.usdz;
    arThumb.src = fmt.thumb;
    arThumb.alt = `View ${part.title} in AR`;
  }

  renderSpecTable(part, itemSpecs.get(part.id), catPiece);

  byId('dl-glb').href = catPiece?.files?.glb?.url || fmt.glb;
  byId('dl-gltf').href = catPiece?.files?.gltf?.url || fmt.gltf;
  byId('dl-usdz').href = catPiece?.files?.usdz?.url || fmt.usdz;
  byId('dl-build').href = fmt.buildPy;
  byId('dl-json').href = fmt.partJson;
  byId('view-contact').href = fmt.contact;
  byId('manual-link').hidden = true;
  showText('copy', 'Copy link');
  showText('copy-status', '');
  byId('exhibit').hidden = false;

  if (focusViewer) {
    bench.focus(part.id);
  }

  await ensureViewerMounted();

  const specDoc = await loadPartSpec(part.id);
  if (activeId === part.id && specDoc) {
    renderSpecTable(part, specDoc, liveCatalogDoc?.pieces?.find(p => (p.item_id || p.id) === part.id));
  }
}

function paintCard(part) {
  const fmt = partFormats(part.id);
  const catPiece = liveCatalogDoc?.pieces?.find(p => (p.item_id || p.id) === part.id);
  const pieceHref = catPiece?.piece_url || pieceUrl(part.id);

  const li = make('li', 'card-wrap');
  const card = make('article', 'prop-card');

  const previewLink = make('a', 'card-preview');
  previewLink.href = `#${part.id}`;
  const img = make('img');
  img.src = fmt.thumb;
  img.alt = `${part.id.toUpperCase()} ${part.title}`;
  img.loading = 'lazy';
  previewLink.append(img);

  const body = make('div', 'prop-body');
  const top = make('div', 'prop-top');
  top.append(
    make('span', 'prop-id', part.id.toUpperCase()),
    make('span', 'pill', part.geometry?.animations > 0 ? 'Animated · 0.000m' : 'Verified · 0.000m'),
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
  const piecePage = make('a', '', 'Piece page ↗');
  piecePage.href = pieceHref;
  piecePage.target = '_blank';
  piecePage.rel = 'noopener';
  const ar = make('a', 'ar-chip');
  ar.setAttribute('rel', 'ar');
  ar.href = catPiece?.files?.usdz?.url || fmt.usdz;
  const arMini = make('img');
  arMini.src = fmt.thumb;
  arMini.alt = '';
  arMini.width = 18;
  arMini.height = 18;
  ar.append(arMini, make('span', '', 'AR'));
  const dlBuild = make('a', '', 'build.py');
  dlBuild.href = fmt.buildPy;
  dlBuild.target = '_blank';
  const contactBtn = make('button', 'link-btn', '4-view');
  contactBtn.type = 'button';
  contactBtn.addEventListener('click', () => openLightbox(fmt.contact, `${part.id.toUpperCase()} — ${part.title}`));

  actions.append(inspect, piecePage, ar, dlBuild, contactBtn);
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
  const totalSlots = museum.board?.tickets?.size ?? museum.index.counts?.total ?? sortedBuilt.length;
  const openCount = museum.board ? museum.board.open : Math.max(0, totalSlots - sortedBuilt.length);
  showText('stat-built', `${sortedBuilt.length} / ${totalSlots} parts`);
  showText('stat-built-sub', `${sortedBuilt.length} built · ${openCount} open on the desk`);

  cards.clear();
  byId('catalogue').replaceChildren(...sortedBuilt.map(paintCard));
  byId('collection').hidden = sortedBuilt.length === 0;

  const openList = museum.openSlots().length ? museum.openSlots() : [...fallback.values()];
  const tierVal = byId('tier-filter')?.value ?? 'all';
  const filteredSlots = openList.filter(s => tierVal === 'all' || s.tier === tierVal);
  byId('slots').replaceChildren(...filteredSlots.map(slotCard));
  showText('slot-count', `${filteredSlots.length} open slot${filteredSlots.length === 1 ? '' : 's'} ready for contributors and their agents`);
  byId('workshop').hidden = openList.length === 0;

  byId('load-status').hidden = sortedBuilt.length > 0;
  if (sortedBuilt.length > 0) {
    const hasHashMatch = Boolean(location.hash && sortedBuilt.some(p => `#${p.id}` === location.hash));
    const chosen = selectExhibit(sortedBuilt, location.hash);
    if (chosen && chosen.id !== activeId) {
      void paintExhibit(chosen, { focusViewer: hasHashMatch });
    }
  }
}

function openLightbox(src, caption) {
  const lb = byId('lightbox');
  const img = byId('lb-img');
  const cap = byId('lb-cap');
  if (!lb || !img || !cap) return;
  img.src = src;
  img.alt = caption || '';
  cap.textContent = caption || '';
  lb.classList.add('open');
}

function closeLightbox() {
  const lb = byId('lightbox');
  const img = byId('lb-img');
  if (lb) lb.classList.remove('open');
  if (img) img.src = '';
}

async function loadExtras() {
  try {
    const manifest = await (await fetch('./kit/materials/manifest.json')).json();
    const grid = byId('mats-grid');
    if (grid && manifest?.materials) {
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
byId('lb-close')?.addEventListener('click', closeLightbox);
byId('lightbox')?.addEventListener('click', e => { if (e.target === byId('lightbox')) closeLightbox(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLightbox(); });
document.querySelectorAll('img[data-caption]').forEach(img => {
  img.addEventListener('click', () => openLightbox(img.getAttribute('src'), img.getAttribute('data-caption')));
});

window.addEventListener('hashchange', () => {
  const id = location.hash.slice(1);
  const match = museum.parts().find(p => p.id === id);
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
