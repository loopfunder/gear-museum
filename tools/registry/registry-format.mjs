// Shared registry index builder for gear-museum. Resolves makers from desk/credits.json or piece metadata (never git history).
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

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
  try {
    const doc = JSON.parse(readFileSync(gltfPath, 'utf8'));
    const accessors = Array.isArray(doc.accessors) ? doc.accessors : [];
    const meshes = Array.isArray(doc.meshes) ? doc.meshes : [];
    let vertices = 0;
    let triangles = 0;
    for (const m of meshes) {
      for (const p of m.primitives ?? []) {
        const pos = p.attributes?.POSITION;
        if (Number.isInteger(pos) && accessors[pos]) {
          vertices += Number(accessors[pos].count || 0);
        }
        const idx = p.indices;
        if (Number.isInteger(idx) && accessors[idx]) {
          triangles += Math.floor(Number(accessors[idx].count || 0) / 3);
        } else if (Number.isInteger(pos) && accessors[pos]) {
          triangles += Math.floor(Number(accessors[pos].count || 0) / 3);
        }
      }
    }
    return {
      vertices,
      triangles,
      materials: Array.isArray(doc.materials) ? doc.materials.length : 0,
      animations: Array.isArray(doc.animations) ? doc.animations.length : 0,
    };
  } catch {
    return null;
  }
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
    const entry = {
      id,
      item_id: id,
      title: meta?.title ?? specDoc.title ?? id,
      category: specDoc.detail?.tier ?? null,
      built,
      builder,
      preview: thumbRel,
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
