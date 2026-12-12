import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import {
  BENCH_LAYOUT,
  CATALOG_URL,
  SHARED_VIEWER_URL,
  createBenchViewer,
  fallbackCatalogFromIndex,
  pieceUrl,
  placeGear,
} from '../src/shared-viewer.js';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const indexData = JSON.parse(readFileSync(join(ROOT, 'parts/index.json'), 'utf8'));

test('gear-museum loads the shared Loopfunder viewer at true scale with zero third-party CDNs or model-viewer tags', () => {
  assert.equal(SHARED_VIEWER_URL, 'https://loopfunder.com/js/hb-viewer/v1/hb-viewer.js');
  assert.equal(CATALOG_URL, 'https://loopfunder.com/catalog/gear-museum.json');

  const html = readFileSync(join(ROOT, 'index.html'), 'utf8');
  assert.doesNotMatch(html, /model-viewer/i, 'index.html must not contain <model-viewer> or its script');
  assert.doesNotMatch(html, /ajax\.googleapis\.com/i, 'index.html must not load from ajax.googleapis.com');
  assert.doesNotMatch(html, /https?:\/\/[^"'\s]*(?:cdn|unpkg|jsdelivr|googleapis|cdnjs|esm\.sh|skypack)/i);
  assert.match(html, /id="motion"/, 'index.html must include the Pause/Play motion control');

  for (const file of readdirSync(join(ROOT, 'src')).filter((f) => f.endsWith('.js'))) {
    const code = readFileSync(join(ROOT, 'src', file), 'utf8');
    assert.doesNotMatch(code, /model-viewer/i, `src/${file} must not reference model-viewer`);
    assert.doesNotMatch(code, /\.innerHTML\b/, `src/${file} must not use innerHTML`);
    assert.doesNotMatch(code, /\bBENCH_SCALE\b/, `src/${file} must place gears at true scale without BENCH_SCALE`);
  }
});

test('placeGear preserves the curated workbench arrangement at true scale (metres) with non-overlapping positions', () => {
  assert.equal(Object.keys(BENCH_LAYOUT).length, 19);

  const placements = [];
  for (let i = 1; i <= 30; i++) {
    const id = `k${String(i).padStart(3, '0')}`;
    const p = placeGear({ item_id: id }, i - 1);
    assert.equal(p.scale, 1);
    assert.equal(p.position[1], 0);
    assert.ok(Number.isFinite(p.position[0]) && Number.isFinite(p.position[2]));
    assert.ok(Number.isFinite(p.rotationY));
    placements.push({ id, ...p });
  }

  // Check k001 matches tools/render_world.py (-0.30, -0.18, 8 deg) in metres converted to Y-up (x, 0, -y)
  const k1 = placements[0];
  assert.ok(Math.abs(k1.position[0] - (-0.30)) < 1e-6);
  assert.ok(Math.abs(k1.position[2] - 0.18) < 1e-6);
  assert.ok(Math.abs(k1.rotationY - (8 * Math.PI / 180)) < 1e-6);

  for (let i = 0; i < placements.length; i++) {
    for (let j = i + 1; j < placements.length; j++) {
      const d = Math.hypot(
        placements[i].position[0] - placements[j].position[0],
        placements[i].position[2] - placements[j].position[2],
      );
      assert.ok(d >= 0.11, `${placements[i].id} and ${placements[j].id} are too close (${d} m)`);
    }
  }
});

test('fallbackCatalogFromIndex builds valid piece entries with Loopfunder piece URLs and local thumbnails', () => {
  const cat = fallbackCatalogFromIndex(indexData);
  const builtCount = indexData.items.filter((i) => i.built).length;
  assert.equal(cat.project.slug, 'gear-museum');
  assert.ok(builtCount >= 14);
  assert.equal(cat.pieces.length, builtCount);
  for (const p of cat.pieces) {
    assert.equal(p.piece_url, pieceUrl(p.item_id));
    assert.match(p.piece_url, /^https:\/\/loopfunder\.com\/help-build\/gear-museum\/piece\/k\d{3}$/);
    assert.ok(p.maker && p.maker.length > 0);
    assert.ok(p.files?.gltf?.url?.endsWith('/part.gltf'));
    assert.ok(p.thumbnail_url?.endsWith('.jpg'));
    assert.equal(Array.isArray(p.size_m), true);
    assert.equal(p.size_m.length, 3);
  }
});

test('createBenchViewer mounts with animate:true, supports play/pause/toggleMotion and reduced motion state updates', async () => {
  const mounts = [];
  const focused = [];
  const animStates = [];
  let playCalls = 0;
  let pauseCalls = 0;
  let framed = 0;
  let picked = null;
  let disposed = 0;

  const container = { querySelector: () => null };
  const bench = createBenchViewer({
    container,
    onPick: (id) => { picked = id; },
    onAnimationState: (st) => { animStates.push(st); },
    mountViewer: async (_el, opts) => {
      mounts.push(opts);
      return {
        focus(id) { focused.push(id); },
        frame() { framed += 1; },
        play() {
          playCalls += 1;
          opts.onAnimationState?.({ playing: true, hasAnimations: true });
        },
        pause() {
          pauseCalls += 1;
          opts.onAnimationState?.({ playing: false, hasAnimations: true });
        },
        dispose() { disposed += 1; },
      };
    },
  });

  const liveCatalog = {
    project: { slug: 'gear-museum', piece_count: 2 },
    pieces: [
      { item_id: 'k001', title: 'Involute Spur Gear 24T M4', maker: '~gear-kit-smith', piece_url: pieceUrl('k001'), files: { glb: { url: 'https://example.test/k001.glb' } } },
      { item_id: 'k007', title: 'Planetary Epicyclic Gear Stage', maker: '~gear-kit-smith', piece_url: pieceUrl('k007'), files: { glb: { url: 'https://example.test/k007.glb' } } },
    ],
  };

  bench.focus('k007');
  await bench.mountCatalog(indexData, liveCatalog);

  assert.equal(mounts.length, 1);
  assert.equal(mounts[0].mode, 'scene');
  assert.equal(mounts[0].look, 'studio');
  assert.equal(mounts[0].animate, true);
  assert.equal(mounts[0].animControl, false);
  assert.equal(mounts[0].maxLoaded, liveCatalog.pieces.length);
  assert.equal(mounts[0].placeholder, 'none');
  assert.deepEqual(mounts[0].ground, { kind: 'studio' });
  assert.deepEqual(focused, ['k007']);

  // Simulate reduced-motion initial paused state reported by hb-viewer
  mounts[0].onAnimationState({ playing: false, hasAnimations: true });
  assert.equal(bench.isPlaying(), false);

  // Toggle starts playback (Play button works under reduced motion)
  bench.toggleMotion();
  assert.equal(playCalls, 1);
  assert.equal(bench.isPlaying(), true);

  // Toggle pauses playback
  bench.toggleMotion();
  assert.equal(pauseCalls, 1);
  assert.equal(bench.isPlaying(), false);

  bench.resetOverview();
  assert.equal(framed, 1);

  mounts[0].onPick(liveCatalog.pieces[0]);
  assert.equal(picked, 'k001');

  bench.dispose();
  assert.equal(disposed, 1);
});

test('Pages workflow publishes desk/items so part specs load without 404s', () => {
  const workflow = readFileSync(join(ROOT, '.github/workflows/main.yml'), 'utf8');
  assert.match(workflow, /cp -R desk\/items _site\/desk\/items/);
  const built = indexData.items.filter((item) => item?.built === true);
  assert.ok(built.length > 0);
  for (const item of built) {
    const doc = JSON.parse(readFileSync(join(ROOT, 'desk/items', `${item.id}.json`), 'utf8'));
    assert.equal(doc.item_id, item.id);
    assert.ok(doc.spec?.specs && Object.keys(doc.spec.specs).length > 0, `${item.id} should have spec.specs`);
  }
});

test('overview dismisses the credit and restores the authored workbench camera', async () => {
  const root = new EventTarget();
  class Key extends Event {
    constructor(type, init) {
      super(type, init);
      this.key = init.key;
    }
  }
  root.ownerDocument = { defaultView: { KeyboardEvent: Key } };
  const keys = [];
  root.addEventListener('keydown', event => {
    keys.push(event.key);
    if (event.key === '0') event.preventDefault();
  });
  const bench = createBenchViewer({
    container: { querySelector: selector => selector === '.hbv-root' ? root : null },
    mountViewer: async () => ({ frame: () => assert.fail('already reset') }),
  });
  await bench.mountCatalog(indexData);
  bench.resetOverview();
  assert.deepEqual(keys, ['Escape', '0']);
});
