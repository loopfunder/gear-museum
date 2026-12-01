// Attribution follows the most recent addition, including after a desk removal.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { addedBy, authorFrom, buildMachinesIndex } from '../tools/registry/build-machines-index.mjs';

const hasGit = spawnSync('git', ['--version']).status === 0;

function makeRepo() {
  const root = mkdtempSync(join(tmpdir(), 'registry-git-'));
  const repo = join(root, 'repo');
  mkdirSync(join(repo, 'machines'), { recursive: true });
  const git = (email, name, date, ...args) =>
    execFileSync('git', ['-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...args], {
      cwd: repo,
      env: { PATH: process.env.PATH, HOME: root, GIT_CONFIG_NOSYSTEM: '1', GIT_AUTHOR_NAME: name, GIT_AUTHOR_EMAIL: email, GIT_COMMITTER_NAME: name, GIT_COMMITTER_EMAIL: email, GIT_AUTHOR_DATE: date, GIT_COMMITTER_DATE: date },
      stdio: ['ignore', 'pipe', 'pipe'],
    }).toString();
  git('t@example.invalid', 't', '2026-01-01T00:00:00Z', 'init', '-q', '-b', 'main', '--template=');
  return { root, repo, git };
}

const ALICE = '11+alice@users.noreply.github.com';
const BOB = '22+bob@users.noreply.github.com';
const DESK = '363262555+loopfunder-desk[bot]@users.noreply.github.com';

test('registry lists verified machines in slot order, preserving author and exact motion', () => {
  const readSeed = file => readFileSync(new URL(`../machines/${file}`, import.meta.url), 'utf8');
  const { index, skipped } = buildMachinesIndex([
    { file: 'a002.json', text: readSeed('a002.json'), email: BOB, name: 'Bob' },
    { file: 'a001.json', text: readSeed('a001.json'), email: ALICE, name: 'Alice' },
    { file: 'a003.json', text: '{broken', email: ALICE, name: 'Alice' },
  ]);
  assert.deepEqual(index.machines.map(m => [m.id, m.author, m.ratio]), [['a001', 'alice', '1/1'], ['a002', 'bob', '6/1']]);
  assert.deepEqual(index.machines[1].rates, ['1/1', '-12/5', '-12/5', '6/1']);
  assert.equal(index.machines[1].phase_quarters.length, index.machines[1].gears.length);
  assert.deepEqual(skipped.map(s => s.file), ['a003.json']);
});

test('authorFrom honours Builder: ~name only from the desk App', () => {
  assert.equal(authorFrom({ email: DESK, name: 'loopfunder-desk[bot]', message: 'a004 (#1)\n\nBuilder: ~carol' }), '~carol');
  assert.equal(authorFrom({ email: ALICE, name: 'Alice', message: 'a004 (#1)\n\nBuilder: ~carol' }), 'alice');
});

test('real git: a machine removed by the desk and added again is credited to the newest adder', { skip: !hasGit && 'git not installed' }, () => {
  const { root, repo, git } = makeRepo();
  try {
    const commit = (email, name, date, msg) => (git(email, name, date, 'add', '-A'), git(email, name, date, 'commit', '-q', '-m', msg));
    writeFileSync(join(repo, 'machines', 'a004.json'), '{"id":"a004","v":1}');
    commit(ALICE, 'Alice', '2026-02-01T00:00:00Z', 'a004 (#1)');
    assert.equal(authorFrom(addedBy('a004.json', repo)), 'alice');

    rmSync(join(repo, 'machines', 'a004.json'));
    commit(DESK, 'loopfunder-desk[bot]', '2026-03-01T00:00:00Z', 'Remove a004 (#2)');
    writeFileSync(join(repo, 'machines', 'a004.json'), '{"id":"a004","v":2}');
    // Credit follows history, not dates: a re-adding commit with an earlier date is still the newest addition.
    commit(BOB, 'Bob', '2026-01-15T00:00:00Z', 'a004 (#3)');
    assert.equal(authorFrom(addedBy('a004.json', repo)), 'bob');

    rmSync(join(repo, 'machines', 'a004.json'));
    commit(DESK, 'loopfunder-desk[bot]', '2026-04-01T00:00:00Z', 'Remove a004 (#4)');
    writeFileSync(join(repo, 'machines', 'a004.json'), '{"id":"a004","v":3}');
    commit(DESK, 'loopfunder-desk[bot]', '2026-05-01T00:00:00Z', 'a004 (#5)\n\nBuilder: ~carol');
    assert.equal(authorFrom(addedBy('a004.json', repo)), '~carol');
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('real git: a machine never removed keeps its only adder, and a missing file gives no author', { skip: !hasGit && 'git not installed' }, () => {
  const { root, repo, git } = makeRepo();
  try {
    writeFileSync(join(repo, 'machines', 'a004.json'), '{}');
    git(ALICE, 'Alice', '2026-02-01T00:00:00Z', 'add', '-A');
    git(ALICE, 'Alice', '2026-02-01T00:00:00Z', 'commit', '-q', '-m', 'a004 (#1)');
    writeFileSync(join(repo, 'machines', 'a004.json'), '{"edited":true}');
    git(BOB, 'Bob', '2026-03-01T00:00:00Z', 'commit', '-q', '-am', 'edit a004');
    assert.equal(authorFrom(addedBy('a004.json', repo)), 'alice', 'an edit is not an addition');
    assert.deepEqual(addedBy('a099.json', repo), {});
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
