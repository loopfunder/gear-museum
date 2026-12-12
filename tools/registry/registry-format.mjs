// Shared registry index builder for gear-museum. Resolves makers from desk/credits.json or piece metadata (never git history).
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { round, sceneBounds, sha256 } from '../remix/lib.mjs';

const CATALOG = 'parts';
const PROBE_FILE = 'part.gltf';
const META_FILE = 'part.json';

function loadCredits(root) {
  const abs = join(root, 'desk/credits.json');
  if (!existsSync(abs)) return new Map();
  try {
    const doc = JSON.parse(readFileSync(abs, 'utf8'));
    if (doc?.schema !== 'loopfunder-desk-credits-v1' || !doc.items || typeof doc.items !== 'object') return new Map();
    const map = new Map();
    for (const [id, entry] of Object.entries(doc.items)) {
      if (typeof entry?.maker === 'string' && entry.maker.trim()) map.set(id, entry.maker.trim());
    }
    return map;
  } catch {
    return new Map();
  }
}

function makerFromMeta(meta) {
  if (!meta || typeof meta !== 'object') return null;
  for (const key of ['maker', 'handle', 'author']) {
    const val = typeof meta[key] === 'string' ? meta[key].trim() : '';
    if (val) return val;
  }
  return null;
}

function summarizeGltf(gltfPath) {
  const source = readFileSync(gltfPath);
  const doc = JSON.parse(source);
  const { accessors = [], animations = [], materials = [] } = doc;
  // Walk the active scene. Bolts and other linked meshes contribute once per instance.
  let vertices = 0;
  let triangles = 0;
  function visit(id) {
    const node = doc.nodes[id];
    if (node.mesh != null) {
      for (const p of doc.meshes[node.mesh].primitives) {
        const pos = accessors[p.attributes.POSITION];
        vertices += pos.count;
        triangles += Math.floor((accessors[p.indices] ?? pos).count / 3);
      }
    }
    for (const child of node.children ?? []) visit(child);
  }
  for (const id of doc.scenes[doc.scene ?? 0].nodes) visit(id);
  const duration = Math.max(0, ...animations.flatMap(({ samplers }) =>
    samplers.map(({ input }) => {
      const times = accessors[input];
      return (times.max?.[0] ?? 0) - (times.min?.[0] ?? 0);
    })));
  return {
    vertices,
    triangles,
    materials: materials.length,
    animations: animations.length,
    duration_s: round(duration, 3),
    bounds: { extent: sceneBounds(doc).size.map(m => round(m, 6)) },
    sha256: sha256(source),
  };
}

export function buildIndexData(root, { local = false } = {}) {
  const creditsById = loadCredits(root);
  const deskItemsDir = join(root, 'desk/items');
  const ids = existsSync(deskItemsDir)
    ? readdirSync(deskItemsDir).filter((n) => /^k\d{3}\.json$/.test(n)).map((n) => n.slice(0, -5)).sort()
    : [];
  const items = [];
  const credits = [];
  const openSlots = [];

  for (const id of ids) {
    const specDoc = JSON.parse(readFileSync(join(deskItemsDir, `${id}.json`), 'utf8'));
    const probeRel = `${CATALOG}/${id}/${PROBE_FILE}`;
    const metaRel = `${CATALOG}/${id}/${META_FILE}`;
    const built = existsSync(join(root, probeRel));
    let meta = null;
    if (built && existsSync(join(root, metaRel))) {
      try { meta = JSON.parse(readFileSync(join(root, metaRel), 'utf8')); } catch { meta = null; }
    }
    const builder = !built ? null : (creditsById.get(id) ?? (local ? null : makerFromMeta(meta)));
    const geometry = built ? summarizeGltf(join(root, probeRel)) : null;
    const thumbRel = existsSync(join(root, 'thumbs', `${id}.jpg`)) ? `thumbs/${id}.jpg` : null;
    const contact = ['jpg', 'png']
      .map(ext => `renders/contact-${id}.${ext}`)
      .find(path => existsSync(join(root, path))) ?? null;
    const entry = {
      id,
      item_id: id,
      title: meta?.title ?? specDoc.title ?? id,
      category: specDoc.detail?.tier ?? null,
      built,
      builder,
      preview: thumbRel,
      contact,
      geometry,
      part: meta,
    };
    items.push(entry);
    if (built) {
      credits.push({ id, title: entry.title, maker: builder });
    } else {
      openSlots.push({
        id,
        title: specDoc.title,
        tier: specDoc.detail?.tier ?? 'starter',
        points: specDoc.points ?? 1,
        summary: specDoc.detail?.summary ?? '',
        effort: specDoc.detail?.effort ?? { minutes: 15, model: 'light' },
        measures: specDoc.detail?.needs ?? specDoc.detail?.measures ?? [],
      });
    }
  }

  const builtCount = items.filter((i) => i.built).length;
  return {
    version: 2,
    project: 'gear-museum',
    generated_by: 'tools/registry/build-parts-index.mjs',
    counts: { total: items.length, built: builtCount, open: items.length - builtCount },
    credits,
    items,
    open_slots: openSlots,
  };
}
