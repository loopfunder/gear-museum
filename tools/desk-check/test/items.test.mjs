import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(fileURLToPath(new URL('../../..', import.meta.url)));
const readJson = (rel) => JSON.parse(readFileSync(join(ROOT, rel), 'utf8'));

test('all 30 item specs (k001..k030), kit.json, credits.json, and plinths.json agree', () => {
  const kit = readJson('desk/kit.json');
  const manifest = readJson('kit/materials/manifest.json');
  const validMats = Object.keys(manifest.materials).sort();
  const credits = readJson('desk/credits.json');
  const plinths = readJson('src/plinths.json');

  assert.equal(kit.archetype, 'parametric-kit');
  assert.equal(kit.seedIds.length, 14);

  const builtIds = new Set(kit.seedIds);
  const plinthIds = new Set(plinths.map((p) => p.id));
  assert.equal(plinths.length, 16);

  for (let i = 1; i <= 30; i++) {
    const id = `k${String(i).padStart(3, '0')}`;
    const item = readJson(`desk/items/${id}.json`);
    assert.equal(item.item_id, id);
    assert.equal(item.slot_path, `parts/${id}`);
    assert.ok(Number.isInteger(item.points) && item.points >= 1 && item.points <= 200);
    assert.equal(typeof item.title, 'string');
    assert.ok(item.title.length >= 4 && item.title.length <= 120);
    assert.ok(item.detail && typeof item.detail.summary === 'string' && item.detail.summary.length >= 20 && item.detail.summary.length <= 600);
    assert.ok(['starter', 'standard', 'showcase'].includes(item.detail.tier));
    assert.ok(Number.isInteger(item.detail.effort?.minutes) && item.detail.effort.minutes >= 1 && item.detail.effort.minutes <= 600);
    assert.ok(['light', 'standard', 'heavy'].includes(item.detail.effort?.model));
    const allowedDetailKeys = new Set(['summary', 'tier', 'effort', 'preview', 'needs']);
    for (const key of Object.keys(item.detail)) {
      assert.ok(allowedDetailKeys.has(key), `${id} detail.${key} is not allowed by desk-detail contract`);
    }
    if (item.detail.needs !== undefined) {
      assert.ok(Array.isArray(item.detail.needs) && item.detail.needs.length >= 1 && item.detail.needs.length <= 8);
      for (const line of item.detail.needs) {
        assert.ok(typeof line === 'string' && line.length >= 1 && line.length <= 120);
      }
    }
    assert.ok(Buffer.byteLength(JSON.stringify(item.detail), 'utf8') <= 4000);
    assert.ok(item.spec.specs && typeof item.spec.specs === 'object' && Object.keys(item.spec.specs).length > 0, `${id} missing spec.specs`);
    assert.deepEqual([...item.spec.allowed_materials].sort(), validMats);
    assert.equal(item.spec.limits.max_bytes, 8388608);
    assert.equal(item.spec.limits.max_files, 3);
    assert.equal(item.spec.limits.max_build_py_bytes, 65536);

    if (i <= 14) {
      assert.ok(builtIds.has(id), `${id} should be in kit.seedIds`);
      assert.ok(!plinthIds.has(id), `${id} should not be an open plinth`);
      assert.ok(credits.items[id]?.maker === '~gear-kit-smith', `${id} missing credit`);
      assert.ok(existsSync(join(ROOT, 'parts', id, 'build.py')));
      assert.ok(existsSync(join(ROOT, 'parts', id, 'part.gltf')));
      assert.ok(existsSync(join(ROOT, 'parts', id, 'part.json')));
    } else {
      assert.ok(!builtIds.has(id), `${id} should be open`);
      assert.ok(plinthIds.has(id), `${id} should appear in src/plinths.json`);
    }
  }
});
