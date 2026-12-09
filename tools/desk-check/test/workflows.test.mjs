import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

const shared = new URL('../', import.meta.url);
const root = existsSync(new URL('.github/workflows/desk-check.yml', shared)) ? shared : new URL('../../../', import.meta.url);
const read = (name) => readFileSync(new URL(`.github/workflows/${name}.yml`, root), 'utf8');

test('workflows use explicit read permissions, timeouts and no expressions inside scripts', () => {
  for (const name of ['desk-check', 'main']) {
    const workflow = read(name);
    assert.match(workflow, /^permissions:\n  contents: read$/m);
    assert.match(workflow, /timeout-minutes: \d+/);
    assert.doesNotMatch(workflow, /secrets\.|contents: write|continue-on-error:/);
    for (const block of workflow.matchAll(/^([ ]*)(?:- )?run: (.*)((?:\n\1 +[^\n]+)*)/gm)) {
      assert.ok(!block[0].includes('${{'), block[0]);
    }
  }
});

test('only production main builds the catalogue, and Pages deployment waits for its successful build', () => {
  const main = read('main');
  assert.match(main, /branches: \[main\]/);
  assert.match(main, /github.ref == 'refs\/heads\/main'/);
  assert.match(main, /needs: build/);
  assert.match(main, /fetch-depth: 0\n\s+persist-credentials: false/);
  assert.match(main, /!github.event.repository.private/);
});

test('desk-check.yml snapshot() accepts a brand-new slot directory and rejects symlinks/top-level edits', () => {
  const wf = read('desk-check');
  const m = wf.match(/python3 - <<'PY'\n([\s\S]*?)\n\s+PY/);
  assert.ok(m, 'Could not find embedded Python slot derivation script in desk-check.yml');
  const rawLines = m[1].split('\n');
  const indent = rawLines.find((l) => l.trim()).match(/^ */)[0].length;
  const pyScript = rawLines.map((l) => l.slice(indent)).join('\n');

  const tmp = mkdtempSync(join(tmpdir(), 'gear-museum-wf-snap-'));
  try {
    mkdirSync(join(tmp, 'base/parts/k001'), { recursive: true });
    writeFileSync(join(tmp, 'base/parts/k001/part.json'), '{}');
    cpSync(join(tmp, 'base/parts'), join(tmp, 'pr/parts'), { recursive: true });

    mkdirSync(join(tmp, 'pr/parts/k015'), { recursive: true });
    writeFileSync(join(tmp, 'pr/parts/k015/build.py'), 'def build_part(): pass\n');
    writeFileSync(join(tmp, 'pr/parts/k015/part.gltf'), '{}');
    writeFileSync(join(tmp, 'pr/parts/k015/part.json'), '{}');
    const ok = spawnSync('python3', ['-c', pyScript], { cwd: tmp, encoding: 'utf8' });
    assert.equal(ok.status, 0, `Expected new slot k015 to pass, stderr=${ok.stderr}`);
    assert.equal(ok.stdout.trim(), 'k015');

    rmSync(join(tmp, 'pr/parts/k015'), { recursive: true, force: true });
    symlinkSync(join(tmp, 'base/parts/k001'), join(tmp, 'pr/parts/k015'));
    const badSym = spawnSync('python3', ['-c', pyScript], { cwd: tmp, encoding: 'utf8' });
    assert.notEqual(badSym.status, 0, 'Symlink slot directory must be rejected');

    rmSync(join(tmp, 'pr/parts/k015'), { force: true });
    writeFileSync(join(tmp, 'pr/parts/index.json'), '{}');
    const badTop = spawnSync('python3', ['-c', pyScript], { cwd: tmp, encoding: 'utf8' });
    assert.notEqual(badTop.status, 0, 'Top-level file under parts/ must be rejected');
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
