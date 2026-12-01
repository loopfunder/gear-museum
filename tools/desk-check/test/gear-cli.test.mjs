import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { evaluateGate } from '../gate.mjs';
import { checkGear } from '../gear.mjs';

const root = new URL('../../../', import.meta.url);
const load = path => readFileSync(new URL(path, root), 'utf8');
const run = (script, ...args) => spawnSync(process.execPath,
  [fileURLToPath(new URL(`tools/desk-check/${script}.mjs`, root)), ...args], { encoding: 'utf8', timeout: 5000 });

const project = JSON.parse(load('desk/project.json'));

test('the gate accepts the format illustration and the quality check identifies its shortfall', () => {
  const example = load('docs/FORMAT.md').split('```json\n')[1].split('\n```')[0];
  const bytes = Buffer.from(example);
  const adapter = {
    entryAt: () => ({ mode: '100644', type: 'blob', oid: 'mock-blob' }),
    existsOnBase: () => false,
    size: () => bytes.length,
    read: () => bytes,
  };
  const valid = evaluateGate({ project, nameStatus: 'A\0machines/a004.json\0', title: 'a004', git: adapter });
  assert.equal(valid.ok, true, valid.reason);
  const result = checkGear(valid.bytes.toString(), { expectedId: valid.itemId, spec: JSON.parse(load('desk/items/a004.json')).spec });
  assert.equal(result.ok, false);
  assert.match(result.errors[0], /2 meshing wheels.*at least 4/);
  for (const path of ['machines/a004.json\n', 'machines/index.json', 'machines/a000.json', 'machines/a121.json']) {
    assert.equal(evaluateGate({ project, nameStatus: `A\0${path}\0`, title: 'a004', git: adapter }).ok, false, path);
  }
});

test('the CI handoff uses only the explicit base specs and catalog and final fails closed', () => {
  const dir = mkdtempSync(join(tmpdir(), 'gear-cli-'));
  try {
    const base = join(dir, 'base-machines');
    const specs = join(dir, 'base-specs');
    const scratch = join(dir, 'scratch');
    for (const path of [base, specs, scratch]) mkdirSync(path);
    const gate = join(scratch, 'gate.json');
    const submission = join(scratch, 'submission.json');
    const item = JSON.parse(load('desk/items/a004.json'));
    const example = load('test/fixtures/a004.json');
    writeFileSync(join(dir, 'legacy.json'), '[]');
    const args = ['--gate', gate, '--existing', base, '--specs', specs, '--out', scratch];
    const final = () => run('final', '--stage', 'gear', '--out', scratch);
    assert.equal(final().status, 1, 'missing verdict fails');
    writeFileSync(gate, JSON.stringify({ kind: 'add', path: item.slot_path, item_id: 'a004', file: 'submission.json' }));
    writeFileSync(submission, example);
    assert.match(run('gear', ...args).stdout, /cannot read desk\/items\/a004/);
    assert.equal(final().status, 1);
    const specPath = join(specs, 'a004.json');
    writeFileSync(specPath, JSON.stringify({ ...item, spec: { ...item.spec, target_num: 2 } }));
    assert.match(run('gear', ...args).stdout, /requires 2\/1/);
    assert.equal(final().status, 1);
    writeFileSync(specPath, JSON.stringify(item));
    const valid = run('gear', ...args);
    assert.equal(valid.status, 0, valid.stdout + valid.stderr);
    assert.match(valid.stdout, /^ACCEPTED: a004 .*ratio -2\/1/m);
    assert.equal(final().status, 0);

    const existing = join(base, 'a001.json');
    writeFileSync(join(specs, 'a001.json'), JSON.stringify({ ...item, item_id: 'a001', slot_path: 'machines/a001.json' }));
    writeFileSync(existing, 'broken JSON');
    assert.match(run('gear', ...args).stdout, /cannot compare machines\/a001/);
    assert.equal(final().status, 1);
    writeFileSync(existing, JSON.stringify({ ...JSON.parse(example), id: 'a001' }));
    assert.match(run('gear', ...args).stdout, /copies a001/);
    assert.equal(final().status, 1);
    rmSync(existing);

    for (const [bytes, reason] of [
      [Buffer.from([0xff]), /valid UTF-8/], [Buffer.from('\ufeff' + example), /byte order mark/],
      [Buffer.from(example + '\0'), /NUL/], [Buffer.alloc(0), /empty/], [Buffer.alloc(4097, 'x'), /too large to verify/],
    ]) {
      writeFileSync(submission, bytes);
      const verdict = run('gear', ...args);
      assert.equal(verdict.status, 1);
      assert.match(verdict.stdout, reason);
      assert.equal(final().status, 1);
    }

    rmSync(submission);
    writeFileSync(gate, JSON.stringify({ kind: 'remove', path: 'machines/a004.json', item_id: 'a004' }));
    assert.equal(run('gear', '--gate', gate, '--out', scratch).status, 0, 'desk removal needs no submission');
    assert.equal(final().status, 0);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
