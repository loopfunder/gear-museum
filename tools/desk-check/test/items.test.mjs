import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { checkGear, driveProfile, fingerprint, inspectMachine, validateSpec } from '../gear.mjs';
import { makeItems } from '../make-items.mjs';
import { renderStudy } from '../../make-thumbs.mjs';

const root = new URL('../../../', import.meta.url);
const load = path => readFileSync(new URL(path, root), 'utf8');
const reserved = new Set(JSON.parse(load('desk/kit.json')).seedIds);
const historical = new Set(JSON.parse(load('desk/legacy.json')));
const items = makeItems();
const studies = JSON.parse(load('tools/plinth-studies.json'));

test('generator matches every item, its commission, preview, estimate and tier allocation', () => {
  const files = readdirSync(new URL('desk/items', root)).sort();
  assert.deepEqual(files, items.map(item => item.item_id + '.json'));
  const counts = { starter:0, standard:0, showcase:0 };
  for (const expected of items) {
    const item = JSON.parse(load('desk/items/' + expected.item_id + '.json'));
    assert.deepEqual(item, expected);
    assert.equal(validateSpec(item.spec), null);
    assert.ok(item.spec.quality);
    assert.equal(item.slot_path, 'machines/' + item.item_id + '.json');
    assert.equal(item.check_kind, 'auto');
    assert.deepEqual(item.depends_on, []);
    assert.ok(item.brief.includes('docs/FORMAT.md'));
    assert.ok(item.brief.includes('local.mjs ' + item.slot_path));
    assert.match(item.acceptance, /ACCEPTED/);
    const { tier, needs, summary, preview, effort } = item.detail;
    assert.equal(summary.split(/\.\s|\.$/).filter(Boolean).length, 2);
    assert.match(preview, /^thumbs\/(slot-)?a\d{3}\.svg$/);
    assert.ok(needs.every(need => item.brief.includes(need) && item.acceptance.includes(need)));
    assert.ok(effort.minutes > 0 && ['light','standard','heavy'].includes(effort.model) && effort.why);
    if (reserved.has(item.item_id)) assert.equal(item.points, 0);
    else {
      assert.equal(item.points, { starter:1, standard:3, showcase:6 }[tier]);
      counts[tier]++;
    }
  }
  assert.deepEqual(counts, { starter:10, standard:10, showcase:10 });
  const sketches = items.filter(i => !reserved.has(i.item_id)).map(item => {
    const svg = renderStudy(item, studies[item.item_id]);
    assert.ok(Buffer.byteLength(svg) < 20000);
    return JSON.stringify(studies[item.item_id]);
  });
  assert.equal(new Set(sketches).size, sketches.length);
});

test('current teaching seeds and the three representative witnesses clear their tiers together', () => {
  // Only designated museum references and reproducible studies participate.
  // Later contributions cannot change this calibration set.
  const existing = [];
  function remember(machine, minimum = 0) {
    existing.push({ name:machine.id, key:fingerprint(machine), profile:driveProfile(machine), minDistance:minimum });
  }
  for (const item of items.filter(i => historical.has(i.item_id))) {
    if (existsSync(new URL(item.slot_path,root))) remember(JSON.parse(load(item.slot_path)));
  }
  for (const item of [...items.filter(i => reserved.has(i.item_id) && !historical.has(i.item_id)), ...items.filter(i => ['a004','a014','a024'].includes(i.item_id))]) {
    const raw = reserved.has(item.item_id) ? load(item.slot_path) : load('test/fixtures/'+item.item_id+'.json');
    const r = checkGear(raw, { expectedId:item.item_id, spec:item.spec, existing });
    assert.ok(r.ok, item.item_id + ': ' + r.errors.join(', '));
    remember(r.machine, item.spec.quality.min_distance);
  }
});

for (const [id,tier,lazyCount] of [['a004','starter',2],['a014','standard',4],['a024','showcase',6]]) {
  test(tier + ' witness meets the floor and its mechanically sound shortcut fails', () => {
    const {spec} = items.find(i => i.item_id === id);
    const raw = load('test/fixtures/'+id+'.json');
    assert.ok(checkGear(raw,{expectedId:id,spec}).ok);
    const lazy = load('test/fixtures/'+id+'-lazy.json');
    assert.ok(inspectMachine(lazy,{expectedId:id,spec}).ok);
    const result = checkGear(lazy,{spec});
    assert.equal(result.ok,false);
    assert.match(result.errors[0],new RegExp(lazyCount+' meshing wheels.*at least '+spec.quality.min_engaged));
  });
}
