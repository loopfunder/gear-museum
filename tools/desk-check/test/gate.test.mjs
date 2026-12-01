// Hostile cases for the pull request gate. Every case here is something a
// stranger's pull request can do, because the author controls the file name,
// the file contents, the file mode and the title.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { evaluateGate, parseNameStatusZ } from '../gate.mjs';
import { isSafePath, globMatch, matchSlot, validateProject } from '../lib/common.mjs';

const project = {
  slug: 'test-project',
  check_name: 'desk-check',
  slots: [
    {
      pattern: '^machines/(?<item>a(?:00[1-9]|0[1-9][0-9]|1[01][0-9]|120))\\.json$',
      item_id: '{item}',
      max_bytes: 64,
    },
  ],
  protected: ['tools/**', '.github/**', 'desk/**', 'tests/**', 'package.json', 'machines/index.json'],
};

// A fake of the read-only git questions the gate asks.
function fakeGit({ head = {}, base = [] } = {}) {
  const blobs = new Map();
  const entries = new Map();
  let n = 0;
  for (const [path, spec] of Object.entries(head)) {
    const oid = `oid${++n}`;
    const content = Buffer.isBuffer(spec.content) ? spec.content : Buffer.from(spec.content ?? '{}');
    blobs.set(oid, { content, size: spec.size ?? content.length });
    entries.set(path, { mode: spec.mode ?? '100644', type: spec.type ?? 'blob', oid });
  }
  const reads = [];
  return {
    reads,
    entryAt: (path) => entries.get(path) ?? null,
    existsOnBase: (path) => base.includes(path),
    size: (oid) => blobs.get(oid).size,
    read: (oid) => {
      reads.push(oid);
      return blobs.get(oid).content;
    },
  };
}

const z = (...parts) => parts.join('\0') + '\0';

function run({ nameStatus, title = 'a004', head, base } = {}) {
  const git = fakeGit({ head, base });
  return { result: evaluateGate({ project, nameStatus, title, git }), git };
}

test('accepts exactly one new machine file in its slot', () => {
  const { result } = run({
    nameStatus: z('A', 'machines/a004.json'),
    head: { 'machines/a004.json': { content: '{"id":"a004"}' } },
  });
  assert.equal(result.ok, true, result.reason);
  assert.equal(result.path, 'machines/a004.json');
  assert.equal(result.itemId, 'a004');
  assert.equal(result.bytes.toString(), '{"id":"a004"}');
});

test('rejects two files', () => {
  const { result } = run({
    nameStatus: z('A', 'machines/a004.json', 'A', 'machines/a005.json'),
    head: { 'machines/a004.json': {}, 'machines/a005.json': {} },
  });
  assert.equal(result.ok, false);
  assert.match(result.reason, /exactly one file/);
});

test('rejects a slot file plus a sneaky change elsewhere', () => {
  const { result } = run({
    nameStatus: z('A', 'machines/a004.json', 'M', '.github/workflows/desk-check.yml'),
    head: { 'machines/a004.json': {} },
  });
  assert.equal(result.ok, false);
  assert.match(result.reason, /exactly one file \(found 2\)/);
});

test('rejects an empty change', () => {
  const { result } = run({ nameStatus: '' });
  assert.equal(result.ok, false);
  assert.match(result.reason, /no files/);
});

test('rejects a modified file', () => {
  const { result } = run({
    nameStatus: z('M', 'machines/a004.json'),
    head: { 'machines/a004.json': {} },
  });
  assert.equal(result.ok, false);
  assert.match(result.reason, /must be added/);
});

test('rejects a deleted file from an ordinary pull request', () => {
  const { result } = run({ nameStatus: z('D', 'machines/a001.json'), base: ['machines/a001.json'] });
  assert.equal(result.ok, false);
  assert.match(result.reason, /removal/);
});

test('rejects a rename or type change status', () => {
  for (const ns of [z('R100', 'machines/a001.json', 'machines/a004.json'), z('T', 'machines/a004.json')]) {
    const { result } = run({ nameStatus: ns, head: { 'machines/a004.json': {} } });
    assert.equal(result.ok, false, ns);
  }
});

test('rejects paths with ..', () => {
  for (const path of ['machines/../machines/a004.json', 'machines/..a004.json', '../a004.json']) {
    const { result } = run({ nameStatus: z('A', path), head: { [path]: {} } });
    assert.equal(result.ok, false, path);
    assert.match(result.reason, /path/);
  }
});

test('rejects shell metacharacters and whitespace in the path', () => {
  const nasty = [
    'machines/a004.json;rm -rf ~',
    'machines/$(id).json',
    'machines/`id`.json',
    'machines/a004.json\nmachines/a005.json',
    'machines/a004 .json',
    "machines/a004'.json",
    'machines/a004.json|tee',
    'machines/*.json',
    'machines/a004.json\\',
    'machines/a' + String.fromCharCode(0xf6) + '004.json',
  ];
  for (const path of nasty) {
    const { result, git } = run({ nameStatus: z('A', path), head: { [path]: {} } });
    assert.equal(result.ok, false, JSON.stringify(path));
    assert.match(result.reason, /path/);
    assert.equal(git.reads.length, 0, 'never reads the blob of a rejected path');
    assert.ok(!result.reason.includes('\n'), 'reason is one line');
  }
});

test('rejects a leading slash, a leading dash and empty segments', () => {
  for (const path of ['/machines/a004.json', '-machines/a004.json', 'machines/-a004.json', 'machines//a004.json', 'machines/a004.json/']) {
    const { result } = run({ nameStatus: z('A', path), head: { [path]: {} } });
    assert.equal(result.ok, false, path);
  }
});

test('rejects protected paths even if a slot pattern were too loose', () => {
  const loose = { ...project, slots: [{ pattern: '^(?<item>.+)$', item_id: 'x', max_bytes: 64 }] };
  const git = fakeGit({ head: { '.github/workflows/evil.yml': {} } });
  const result = evaluateGate({ project: loose, nameStatus: z('A', '.github/workflows/evil.yml'), title: 'x', git });
  assert.equal(result.ok, false);
  assert.match(result.reason, /protected/);
});

test('rejects paths outside every slot', () => {
  for (const path of ['machines/a121.json', 'machines/a000.json', 'machines/A004.json', 'machines/a004.json.js', 'machines/index.json', 'README.md']) {
    const { result } = run({ nameStatus: z('A', path), head: { [path]: {} } });
    assert.equal(result.ok, false, path);
  }
});

test('rejects a symlink, a submodule and an executable file', () => {
  for (const [mode, type] of [['120000', 'blob'], ['160000', 'commit'], ['100755', 'blob'], ['040000', 'tree']]) {
    const { result, git } = run({
      nameStatus: z('A', 'machines/a004.json'),
      head: { 'machines/a004.json': { mode, type } },
    });
    assert.equal(result.ok, false, mode);
    assert.match(result.reason, /regular file/);
    assert.equal(git.reads.length, 0);
  }
});

test('rejects an oversized file before reading it', () => {
  const { result, git } = run({
    nameStatus: z('A', 'machines/a004.json'),
    head: { 'machines/a004.json': { content: 'x'.repeat(65) } },
  });
  assert.equal(result.ok, false);
  assert.match(result.reason, /too large/);
  assert.equal(git.reads.length, 0);
});

test('rejects a blob whose content is larger than its reported size', () => {
  const { result } = run({
    nameStatus: z('A', 'machines/a004.json'),
    head: { 'machines/a004.json': { content: 'x'.repeat(65), size: 10 } },
  });
  assert.equal(result.ok, false);
});

test('rejects invalid UTF-8, NUL bytes and a byte order mark', () => {
  const bad = [
    Buffer.from([0x7b, 0xff, 0xfe, 0x7d]),
    Buffer.from([0xc0, 0xaf]), // overlong '/'
    Buffer.from([0xed, 0xa0, 0x80]), // UTF-16 surrogate
    Buffer.from('{"a":"\u0000"}'),
    Buffer.from([0xef, 0xbb, 0xbf, 0x7b, 0x7d]),
  ];
  for (const content of bad) {
    const { result } = run({ nameStatus: z('A', 'machines/a004.json'), head: { 'machines/a004.json': { content } } });
    assert.equal(result.ok, false, content.toString('hex'));
    assert.match(result.reason, /UTF-8|NUL|byte order/);
  }
});

test('rejects a slot path that already exists on base', () => {
  const { result } = run({
    nameStatus: z('A', 'machines/a004.json'),
    head: { 'machines/a004.json': {} },
    base: ['machines/a004.json'],
  });
  assert.equal(result.ok, false);
  assert.match(result.reason, /already exists/);
});

test('rejects a title that is not the item id', () => {
  for (const title of ['a005', 'A004', 'a004 please merge', 'a004\n::error::forged', '', 'Lease: x']) {
    const { result } = run({ nameStatus: z('A', 'machines/a004.json'), head: { 'machines/a004.json': {} }, title });
    assert.equal(result.ok, false, JSON.stringify(title));
    assert.match(result.reason, /title/);
    assert.ok(!result.reason.includes('\n'));
  }
});

test('accepts a title with surrounding whitespace, like the trusted stage', () => {
  const { result } = run({ nameStatus: z('A', 'machines/a004.json'), head: { 'machines/a004.json': {} }, title: '  a004 ' });
  assert.equal(result.ok, true, result.reason);
});

test('rejects a file the merge ref does not contain', () => {
  const { result } = run({ nameStatus: z('A', 'machines/a004.json'), head: {} });
  assert.equal(result.ok, false);
});

test('parseNameStatusZ refuses malformed input', () => {
  assert.throws(() => parseNameStatusZ('A\0'));
  assert.throws(() => parseNameStatusZ('A machines/a004.json\n'));
  assert.deepEqual(parseNameStatusZ(z('A', 'a', 'M', 'b')), [
    { status: 'A', path: 'a' },
    { status: 'M', path: 'b' },
  ]);
});

test('path helpers', () => {
  assert.equal(isSafePath('machines/a004.json'), null);
  assert.notEqual(isSafePath('a'.repeat(201)), null);
  assert.equal(globMatch('tools/**', 'tools/desk-check/gate.mjs'), true);
  assert.equal(globMatch('tools/**', 'toolsx/a'), false);
  assert.equal(globMatch('package.json', 'package.json'), true);
  assert.equal(globMatch('*.md', 'README.md'), true);
  assert.equal(globMatch('*.md', 'docs/README.md'), false);
  assert.deepEqual(matchSlot(project, 'machines/a120.json')?.itemId, 'a120');
  assert.equal(matchSlot(project, 'machines/a121.json'), null);
});

// Removals. The desk's GitHub App removes a merged machine by opening a pull
// request from a desk/remove-* branch of this repository that deletes exactly
// one slot file. The four facts arrive as untrusted strings through env.
const DESK_BOT_ID = 363262555;
const withBot = { ...project, desk_bot_id: DESK_BOT_ID };
const deskFacts = () => ({ authorId: String(DESK_BOT_ID), headRepo: 'loopfunder/gear-museum', baseRepo: 'loopfunder/gear-museum', headRef: 'desk/remove-a012-0a1b2c3d' });

function runRemoval({ nameStatus = z('D', 'machines/a012.json'), facts = deskFacts(), proj = withBot, base = ['machines/a012.json'], head = {} } = {}) {
  const git = fakeGit({ head, base });
  return { result: evaluateGate({ project: proj, nameStatus, title: 'anything', pr: facts, git }), git };
}

test('removal: one deleted slot file, opened by the desk from its own branch, is accepted without reading content', () => {
  const { result, git } = runRemoval();
  assert.equal(result.ok, true, result.reason);
  assert.equal(result.kind, 'remove');
  assert.equal(result.path, 'machines/a012.json');
  assert.equal(result.itemId, 'a012');
  assert.equal(result.bytes, undefined);
  assert.equal(git.reads.length, 0, 'never reads a blob for a removal');
});

test('removal: rejected when the author is not the desk', () => {
  for (const authorId of ['363262556', '1', '36326255']) {
    const { result } = runRemoval({ facts: { ...deskFacts(), authorId } });
    assert.equal(result.ok, false, authorId);
    assert.match(result.reason, /author/);
  }
});

test('removal: rejected when desk/project.json has no desk_bot_id', () => {
  const { result } = runRemoval({ proj: project });
  assert.equal(result.ok, false);
  assert.match(result.reason, /desk_bot_id/);
});

test('removal: rejected when the head is a fork', () => {
  for (const headRepo of ['mallory/gear-museum', 'loopfunder/gear-museum-fork', 'Loopfunder/Gear-Museum']) {
    const { result } = runRemoval({ facts: { ...deskFacts(), headRepo } });
    assert.equal(result.ok, false, headRepo);
    assert.match(result.reason, /head repository/);
  }
});

test('removal: rejected when the branch does not start with desk/remove-', () => {
  for (const headRef of ['main', 'remove-a012', 'desk/add-a012', 'desks/remove-a012', 'x/desk/remove-a012']) {
    const { result } = runRemoval({ facts: { ...deskFacts(), headRef } });
    assert.equal(result.ok, false, headRef);
    assert.match(result.reason, /branch/);
  }
});

test('removal: rejected when two files are deleted', () => {
  const { result } = runRemoval({ nameStatus: z('D', 'machines/a012.json', 'D', 'machines/a013.json'), base: ['machines/a012.json', 'machines/a013.json'] });
  assert.equal(result.ok, false);
  assert.match(result.reason, /removal must delete exactly one file.*found 2/);
});

test('removal: rejected when the deleted file is outside every slot', () => {
  for (const path of ['README.md', 'machines/a121.json', 'machines/index.json', 'docs/FORMAT.md', 'tools/desk-check/gate.mjs', '.github/workflows/desk-check.yml', 'desk/project.json']) {
    const { result } = runRemoval({ nameStatus: z('D', path), base: [path] });
    assert.equal(result.ok, false, path);
    assert.match(result.reason, /not a slot|protected/, path);
  }
});

test('removal: rejected when a delete comes with an add or an edit', () => {
  for (const ns of [z('D', 'machines/a012.json', 'A', 'machines/a013.json'), z('A', 'machines/a013.json', 'D', 'machines/a012.json'), z('D', 'machines/a012.json', 'M', 'tools/desk-check/gate.mjs')]) {
    const { result, git } = runRemoval({ nameStatus: ns, head: { 'machines/a013.json': {} } });
    assert.equal(result.ok, false, ns);
    assert.match(result.reason, /removal must delete exactly one file and change nothing else/);
    assert.equal(git.reads.length, 0);
  }
});

test('removal: rejected when the file is still in the merge commit or was never on base', () => {
  assert.equal(runRemoval({ head: { 'machines/a012.json': {} } }).result.ok, false);
  assert.equal(runRemoval({ base: [] }).result.ok, false);
});

test('removal: malformed facts are rejected with a reason, never thrown on', () => {
  const bad = {
    authorId: [undefined, null, '', ' 363262555', '363262555 ', '363262555\n', '+363262555', '0363262555', '363262555.0', '3.6e8', '-363262555', '0x15a8a0db', '1'.repeat(25), 363262555, ['363262555'], { toString: () => '363262555' }],
    headRepo: [undefined, null, '', 'loopfunder', 'loopfunder/', '/gear-museum', 'loopfunder/gear-museum/x', 'loopfunder/gear museum', 'loopfunder/gear-museum\n', 'loopfunder/$(id)', 'a'.repeat(40) + '/x', 42],
    baseRepo: [undefined, '', 'loopfunder', 'loopfunder/gear-museum;id', 'loopfunder/gear-museum\n'],
    headRef: [undefined, null, '', 'desk/remove-', 'desk/remove-A012', 'desk/remove-a012/x', 'desk/remove-a012\n', 'desk/remove-a012 ', 'desk/remove-k_012', 'desk/remove-..', 'refs/heads/desk/remove-a012', `desk/remove-${'a'.repeat(81)}`, 42],
  };
  for (const [key, values] of Object.entries(bad)) {
    for (const v of values) {
      let out;
      assert.doesNotThrow(() => (out = runRemoval({ facts: { ...deskFacts(), [key]: v } }).result), `${key}=${String(v)}`);
      assert.equal(out.ok, false, `${key}=${JSON.stringify(v)}`);
      assert.ok(typeof out.reason === 'string' && !out.reason.includes('\n'), 'reason is one line');
    }
  }
  // No facts at all (an old workflow, or a caller that passes none).
  const git = fakeGit({ base: ['machines/a012.json'] });
  assert.equal(evaluateGate({ project: withBot, nameStatus: z('D', 'machines/a012.json'), title: '', git }).ok, false);
  // The longest allowed branch name is accepted.
  assert.equal(runRemoval({ facts: { ...deskFacts(), headRef: `desk/remove-a012-${'a'.repeat(75)}` } }).result.ok, true);
});

test('an added machine behaves exactly as before, with the desk facts present or absent', () => {
  const head = { 'machines/a004.json': { content: '{"id":"a004"}' } };
  for (const facts of [undefined, deskFacts(), { authorId: '1', headRepo: 'mallory/fork', baseRepo: 'loopfunder/gear-museum', headRef: 'main' }, { authorId: 'x\ny', headRepo: '', baseRepo: '', headRef: '' }]) {
    for (const proj of [project, withBot]) {
      const git = fakeGit({ head });
      const result = evaluateGate({ project: proj, nameStatus: z('A', 'machines/a004.json'), title: 'a004', pr: facts, git });
      assert.equal(result.ok, true, result.reason);
      assert.equal(result.kind, 'add');
      assert.equal(result.bytes.toString(), '{"id":"a004"}');
      const bad = evaluateGate({ project: proj, nameStatus: z('A', 'machines/a004.json'), title: 'a005', pr: facts, git: fakeGit({ head }) });
      assert.equal(bad.ok, false);
      assert.match(bad.reason, /title/);
    }
  }
  // Even the desk cannot add through a removal: an add still needs the title and is checked as a machine.
  const { result } = run({ nameStatus: z('M', 'machines/a004.json'), head });
  assert.match(result.reason, /must be added/);
});

test('desk_bot_id in desk/project.json must be a positive integer when present', () => {
  assert.doesNotThrow(() => validateProject(withBot));
  assert.doesNotThrow(() => validateProject(project));
  for (const id of ['363262555', 0, -1, 1.5, null, true, 2 ** 53]) {
    assert.throws(() => validateProject({ ...project, desk_bot_id: id }), /desk_bot_id/, String(id));
  }
});
