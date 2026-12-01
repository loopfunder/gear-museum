import assert from 'node:assert/strict';
import test from 'node:test';
import * as viewer from '../src/viewer.js';

test('a shared exhibit link keeps the museum path, not another exhibit or tracking query', () => {
  assert.equal(typeof viewer.exhibitLink, 'function');
  assert.equal(viewer.exhibitLink('https://example.org/gear-museum/?visit=1#a001', 'a002'),
    'https://example.org/gear-museum/#a002');
});
