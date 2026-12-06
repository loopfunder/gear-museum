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
  assert.equal(formats.contact, './renders/contact-k007.png');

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
