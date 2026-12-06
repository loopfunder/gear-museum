import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { checkParametricBundle } from '../parametric-part.mjs';
import { isProtected, loadProject, matchSlot } from '../lib/common.mjs';
import { readLocalBundle } from '../local.mjs';

const ROOT = resolve(fileURLToPath(new URL('../../..', import.meta.url)));

test('desk/project.json configures Rung-3 parametric-kit with pinned sandbox and rebuild worker', () => {
  const project = loadProject(join(ROOT, 'desk/project.json'));
  assert.equal(project.slug, 'gear-museum');
  assert.equal(project.capability_rung, 3);
  assert.equal(project.slots.length, 1);
  assert.equal(project.slots[0].kind, 'bundle');
  assert.equal(project.slots[0].max_bytes, 8388608);
  assert.equal(project.slots[0].max_files, 3);
  assert.equal(project.slots[0].max_build_py_bytes, 65536);
  assert.equal(project.rebuild_worker.blender_version, '5.3.0');
  assert.match(project.sandbox.image, /@sha256:[a-f0-9]{64}$/);
  assert.equal(matchSlot(project, 'parts/k015/part.gltf').itemId, 'k015');
  assert.equal(matchSlot(project, 'parts/k015/build.py').itemId, 'k015');
  assert.equal(matchSlot(project, 'parts/k015/part.json').itemId, 'k015');
  assert.equal(matchSlot(project, 'parts/k015/extra.png'), null);
  assert.ok(isProtected(project, 'kit/lib/materials.py'));
  assert.ok(isProtected(project, 'tools/build_part.py'));
  assert.ok(isProtected(project, 'parts/index.json'));
  assert.ok(!isProtected(project, 'parts/k015/part.gltf'));
});

test('all 14 built parts k001..k014 pass ast-check.py and parametric-part.mjs', () => {
  for (let i = 1; i <= 14; i++) {
    const id = `k${String(i).padStart(3, '0')}`;
    const dir = join(ROOT, 'parts', id);
    const pyOut = JSON.parse(
      execFileSync('python3', [join(ROOT, 'tools/desk-check/ast-check.py'), join(dir, 'build.py')], {
        encoding: 'utf8',
      }),
    );
    assert.equal(pyOut.ok, true, `${id} AST errors: ${JSON.stringify(pyOut.errors)}`);
    const verdict = checkParametricBundle(dir, { slot: id });
    assert.equal(verdict.status, 'ACCEPTED', `${id} errors: ${verdict.errors.join('; ')}`);
    assert.ok(verdict.metrics.verified_textures >= 9);
    assert.ok(verdict.metrics.triangles >= 400 && verdict.metrics.triangles <= 80000);
  }
});

test('sandbox-entry.mjs prints ACCEPTED JSON for k001 and rejects missing/tampered bundles', () => {
  const ok = spawnSync('node', [join(ROOT, 'tools/desk-check/sandbox-entry.mjs'), join(ROOT, 'parts/k001')], {
    encoding: 'utf8',
  });
  assert.equal(ok.status, 0, ok.stderr);
  const parsed = JSON.parse(ok.stdout);
  assert.equal(parsed.status, 'ACCEPTED');
  assert.equal(parsed.slot, 'k001');

  const tmp = mkdtempSync(join(tmpdir(), 'gm-sandbox-'));
  try {
    const sub = join(tmp, 'k015');
    cpSync(join(ROOT, 'parts/k001'), sub, { recursive: true });
    writeFileSync(join(sub, 'build.py'), 'import os\ndef build_part():\n    return os.getcwd()\n', 'utf8');
    const bad = checkParametricBundle(sub, { slot: 'k015' });
    assert.equal(bad.status, 'REJECTED');
    assert.ok(bad.errors.some((e) => /ast|forbidden|os/i.test(e)), bad.errors.join('; '));

    cpSync(join(ROOT, 'parts/k001/build.py'), join(sub, 'build.py'));
    const meta = JSON.parse(readFileSync(join(sub, 'part.json'), 'utf8'));
    meta.licence = 'MIT';
    writeFileSync(join(sub, 'part.json'), JSON.stringify(meta, null, 2));
    const badLic = checkParametricBundle(sub, { slot: 'k015' });
    assert.equal(badLic.status, 'REJECTED');
    assert.ok(badLic.errors.some((e) => /CC0-1\.0|licence/i.test(e)));
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('ast-check.py rejects unsafe imports and missing build_part()', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gm-ast-'));
  try {
    const badImport = join(tmp, 'bad_import.py');
    writeFileSync(badImport, 'import subprocess\ndef build_part():\n    pass\n', 'utf8');
    const r1 = spawnSync('python3', [join(ROOT, 'tools/desk-check/ast-check.py'), badImport], { encoding: 'utf8' });
    assert.notEqual(r1.status, 0);

    const noEntry = join(tmp, 'no_entry.py');
    writeFileSync(noEntry, 'import math\nx = math.pi\n', 'utf8');
    const r2 = spawnSync('python3', [join(ROOT, 'tools/desk-check/ast-check.py'), noEntry], { encoding: 'utf8' });
    assert.notEqual(r2.status, 0);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('rebuild-compare.py accepts exact match and catches tampered geometry', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gm-cmp-'));
  try {
    const resOk = execFileSync(
      'python3',
      [join(ROOT, 'tools/desk-check/rebuild-compare.py'), join(ROOT, 'parts/k001'), '--rebuilt', join(ROOT, 'parts/k001/part.gltf'), '--json'],
      { encoding: 'utf8' },
    );
    const parsed = JSON.parse(resOk);
    assert.equal(parsed.status, 'ACCEPTED');
    assert.equal(parsed.metrics.chamfer_m, 0);
    assert.equal(parsed.metrics.hausdorff_m, 0);
    assert.equal(parsed.metrics.texture_hashes_match, true);

    const badGltf = join(tmp, 'tampered.gltf');
    const doc = JSON.parse(readFileSync(join(ROOT, 'parts/k001/part.gltf'), 'utf8'));
    doc.animations = [];
    writeFileSync(badGltf, JSON.stringify(doc));
    const rBad = spawnSync(
      'python3',
      [join(ROOT, 'tools/desk-check/rebuild-compare.py'), join(ROOT, 'parts/k001'), '--rebuilt', badGltf, '--json'],
      { encoding: 'utf8' },
    );
    assert.notEqual(rBad.status, 0);
    const badJson = JSON.parse(rBad.stdout);
    assert.equal(badJson.status, 'REJECTED');
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('readLocalBundle accepts valid part dirs and rejects protected or symlinked paths', () => {
  const project = loadProject(join(ROOT, 'desk/project.json'));
  const ok = readLocalBundle(ROOT, join(ROOT, 'parts/k001'), project);
  assert.equal(ok.itemId, 'k001');
  assert.throws(() => readLocalBundle(ROOT, join(ROOT, 'kit/lib'), project), /protected|slot/);
  assert.throws(() => readLocalBundle(ROOT, join(ROOT, '../outside'), project), /bad path|slot/);

  const tmp = mkdtempSync(join(tmpdir(), 'gm-sym-'));
  try {
    const link = join(tmp, 'link');
    symlinkSync(join(ROOT, 'parts/k001'), link);
    assert.throws(() => readLocalBundle(ROOT, link, project), /bad path|slot|symlink/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
