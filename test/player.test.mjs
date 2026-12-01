import assert from 'node:assert/strict';
import test from 'node:test';
import { angleAt, describe, selectExhibit } from '../src/viewer.js';

const sample = {
  id: 'a001', title: 'Bench pair', input: 0, output: 1, author: 'builder',
  gears: [{ x: 8, y: 8, teeth: 8, layer: 0 }, { x: 14, y: 8, teeth: 4, layer: 0 }],
  meshes: [[0, 1]], rates: ['1/1', '-2/1'], phase_quarters: [0, 2],
  gear_count: 2, axle_count: 2, mesh_count: 1, width: 12, height: 8, ratio: '-2/1',
};

test('the animation advances by exact checked signed speed times elapsed input turns', () => {
  const initial = angleAt('0/1', 2, 4, 0);
  assert.equal(initial, Math.PI / 4);
  assert.equal(angleAt('-2/1', 2, 4, 0.125) - initial, -Math.PI / 2);
  assert.equal(angleAt('1/1', 0, 8, 0.125), Math.PI / 4);
});

test('the selected exhibit is derived from a valid hash and unknown hashes are safe', () => {
  const all = [sample, { ...sample, id: 'a002' }];
  assert.equal(selectExhibit(all, '#a002'), all[1]);
  assert.equal(selectExhibit(all, '#not-a-machine'), all[0]);
  assert.equal(selectExhibit([], '#a001'), undefined);
});

test('nonvisual descriptions identify drive ends and each mesh', () => {
  const description = describe(sample);
  assert.match(description, /input gear 1.*output gear 2 into the opposite direction/i);
  assert.match(description, /gear 1.*8 teeth.*layer 1/i);
  assert.match(description, /gear 2.*4 teeth.*layer 1/i);
  assert.match(description, /1 and 2/);
});
