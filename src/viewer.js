export function exhibitLink(page, id) {
  const link = new URL(page);
  link.search = '';
  link.hash = id;
  return link.href;
}

export function selectExhibit(exhibits, hash) {
  return exhibits.find(({ id }) => `#${id}` === hash) ?? exhibits[0];
}

export function claimUrl(id) {
  return 'https://loopfunder.com/help-build/gear-museum?claim=' + encodeURIComponent(id);
}

export function partFormats(id, part = {}) {
  const legacy = part.contact === `renders/contact-${id}.png`;
  const sheet = `./renders/contact-${id}.${legacy ? 'png' : 'jpg'}`;
  const digest = part.geometry?.sha256;
  const version = /^[a-f0-9]{64}$/.test(digest) ? `?v=${digest.slice(0, 12)}` : '';
  return {
    glb: `./parts/${id}/part.glb`,
    gltf: `./parts/${id}/part.gltf` + version,
    usdz: `./parts/${id}/part.usdz`,
    buildPy: `./parts/${id}/build.py`,
    partJson: `./parts/${id}/part.json`,
    thumb: `./thumbs/${id}.jpg` + version,
    contact: part.contact === null ? null : sheet + version,
  };
}

export function describe(part) {
  const title = part?.title ?? part?.id ?? 'Mechanical part';
  const tris = part?.geometry?.triangles ? `${part.geometry.triangles.toLocaleString()} triangles` : 'manifold mesh';
  const anims = part?.geometry?.animations > 0 ? 'kinematic rotation enabled' : 'static model';
  const maker = part?.builder ?? part?.part?.handle ?? 'a contributor';
  return `${title} by ${maker} (${tris}, ${anims}, CC0-1.0).`;
}

export function exhibitNote(part) {
  const note = part?.part?.note ?? part?.detail?.summary ?? '';
  if (note) return note;
  return describe(part);
}


// Pages ships the index, glTFs and optional derivatives together. A previously
// published catalogue can describe a different revision of the same part.
export function matchingFiles(part, catalog) {
  const entry = catalog?.pieces?.find(p => (p.item_id ?? p.id) === part.id);
  const digest = part.geometry?.sha256;
  return digest && digest === entry?.files?.gltf?.sha256 ? entry.files : {};
}

export function clipLabel(part) {
  if (!part.geometry?.animations) return 'Static';
  const seconds = part.geometry.duration_s;
  return seconds ? `Animated · ${seconds} s` : 'Animated';
}
