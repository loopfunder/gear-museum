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

export function partFormats(id) {
  return {
    glb: `./parts/${id}/part.glb`,
    gltf: `./parts/${id}/part.gltf`,
    usdz: `./parts/${id}/part.usdz`,
    buildPy: `./parts/${id}/build.py`,
    partJson: `./parts/${id}/part.json`,
    thumb: `./thumbs/${id}.jpg`,
    contact: `./renders/contact-${id}.png`,
  };
}

export function describe(part) {
  const title = part?.title ?? part?.id ?? 'Mechanical part';
  const tris = part?.geometry?.triangles ? `${part.geometry.triangles.toLocaleString()} triangles` : 'manifold mesh';
  const anims = part?.geometry?.animations > 0 ? 'kinematic rotation enabled' : 'static structural bracket';
  const maker = part?.builder ?? part?.part?.handle ?? '~gear-kit-smith';
  return `${title} by ${maker} (${tris}, ${anims}, CC0-1.0).`;
}

export function exhibitNote(part) {
  const note = part?.part?.note ?? part?.detail?.summary ?? '';
  if (note) return note;
  return describe(part);
}
