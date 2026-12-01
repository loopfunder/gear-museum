import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { checkGear, fingerprint, loadExistingKeys, validateSpec } from '../gear.mjs';
import { fileURLToPath } from 'node:url';

const root = new URL('../../../', import.meta.url);
const load = path => readFileSync(new URL(path, root), 'utf8');

test('all 33 items have valid metadata and the three seeds pass their own specs', () => {
  const items = readdirSync(new URL('desk/items/', root)).filter(file => file.endsWith('.json')).sort();
  assert.deepEqual(items, Array.from({ length: 33 }, (_, i) => `a${String(i + 1).padStart(3, '0')}.json`));
  const keys = [];
  const targets = new Set();
  for (const [i, file] of items.entries()) {
    const item = JSON.parse(load(`desk/items/${file}`));
    assert.equal(item.item_id, file.slice(0, -5));
    assert.equal(item.slot_path, `machines/${file}`);
    assert.equal(item.points, i < 3 ? 0 : i < 13 ? 10 : i < 23 ? 20 : 30);
    assert.ok(item.brief.includes('docs/FORMAT.md'));
    assert.ok(item.brief.includes(`local.mjs ${item.slot_path}`));
    assert.ok(item.acceptance.includes('ACCEPTED'));
    assert.equal(item.check_kind, 'auto');
    assert.equal(validateSpec(item.spec), null, file);
    if (i >= 3) {
      const target = `${item.spec.target_num}/${item.spec.target_den}`;
      assert.ok(!targets.has(target), file);
      targets.add(target);
    }
    if (i >= 3 && !existsSync(new URL('witnesses/', root))) continue;
    const text = load(i < 3 ? item.slot_path : `witnesses/${file}`);
    const result = checkGear(text, { expectedId: item.item_id, spec: item.spec, existing: keys });
    assert.ok(result.ok, `${file}: ${result.errors.join(', ')}`);
    keys.push({ name: file, key: fingerprint(result.machine) });
  }
  assert.equal(loadExistingKeys(fileURLToPath(new URL('machines/', root))).length, 3);
});
