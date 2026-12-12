import assert from 'node:assert/strict';
import test from 'node:test';
import * as viewer from '../src/viewer.js';

test('a shared exhibit link keeps the museum path, not another exhibit or tracking query', () => {
  assert.equal(typeof viewer.exhibitLink, 'function');
  assert.equal(
    viewer.exhibitLink('https://example.org/gear-museum/?visit=1#k001', 'k002'),
    'https://example.org/gear-museum/#k002',
  );
});

test('viewer helpers build 3D format paths, select hash exhibits, and describe parts cleanly', () => {
  const formats = viewer.partFormats('k007');
  assert.equal(formats.glb, './parts/k007/part.glb');
  assert.equal(formats.gltf, './parts/k007/part.gltf');
  assert.equal(formats.usdz, './parts/k007/part.usdz');
  assert.equal(formats.buildPy, './parts/k007/build.py');
  assert.equal(formats.partJson, './parts/k007/part.json');
  assert.equal(formats.thumb, './thumbs/k007.jpg');
  assert.equal(formats.contact, './renders/contact-k007.jpg');

  const items = [{ id: 'k001', title: 'Spur' }, { id: 'k007', title: 'Planetary' }];
  assert.equal(viewer.selectExhibit(items, '#k007').id, 'k007');
  assert.equal(viewer.selectExhibit(items, '#missing').id, 'k001');

  const desc = viewer.describe({
    id: 'k007',
    title: 'Planetary Epicyclic Stage',
    builder: '~gear-kit-smith',
    geometry: { triangles: 9780, animations: 5 },
  });
  assert.match(desc, /Planetary Epicyclic Stage by ~gear-kit-smith/);
  assert.match(desc, /kinematic rotation enabled/);
  assert.match(desc, /CC0-1\.0/);

  assert.equal(
    viewer.exhibitNote({ id: 'k001', part: { note: 'Custom note' } }),
    'Custom note',
  );
});

test('four views follow the available media and only matching formats are offered', () => {
  assert.equal(viewer.partFormats('k007', { contact: null }).contact, null);
  assert.equal(viewer.partFormats('k007', { contact: 'renders/contact-k007.png' }).contact,
    './renders/contact-k007.png');
  const part = { id: 'k030', geometry: { animations: 4, duration_s: 24, sha256: 'a'.repeat(64) } };
  const files = { gltf: { sha256: part.geometry.sha256 }, glb: { url: 'current.glb' } };
  const catalog = { pieces: [{ id: part.id, files }] };
  assert.equal(viewer.clipLabel(part), 'Animated · 24 s');
  assert.equal(viewer.clipLabel({}), 'Static');
  assert.equal(viewer.matchingFiles(part, catalog), files);
  assert.match(viewer.partFormats(part.id, part).thumb, /k030\.jpg\?v=a{12}$/);
  files.gltf.sha256 = 'b'.repeat(64);
  assert.deepEqual(viewer.matchingFiles(part, catalog), {});
  assert.deepEqual(viewer.matchingFiles(part, null), {});
});
