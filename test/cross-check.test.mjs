import assert from 'node:assert/strict';
import test from 'node:test';
import { checkGear, fingerprint, inspectMachine } from '../tools/desk-check/gear.mjs';

const gear = (x, y, teeth = 8, layer = 0) => ({ x, y, teeth, layer });
const pair = {
  id: 'a004', title: 'Bench pair', input: 0, output: 1,
  gears: [gear(8, 8), gear(14, 8, 4)], meshes: [[0, 1]],
};
const limits = { max_width: 160, max_height: 160, max_gears: 16, target_num: -2, target_den: 1 };
const check = (data, options = {}) => checkGear(JSON.stringify(data), { expectedId: pair.id, spec: limits, ...options });
const change = (alter, data = pair) => { const copy = structuredClone(data); alter(copy); return copy; };

test('a 2 to 1 reversing pair gives an exact signed fraction and board footprint', () => {
  const result = check(pair);
  assert.equal(result.ok, true, result.errors.join(', '));
  assert.deepEqual(result.stats, { gear_count: 2, axle_count: 2, mesh_count: 1, width: 12, height: 8, ratio: '-2/1' });
});

const square = {
  ...pair,
  gears: [gear(8, 8, 4), gear(12, 8, 4), gear(12, 12, 4), gear(8, 12, 4)],
  meshes: [[0, 1], [1, 2], [2, 3], [3, 0]], output: 2,
};
const locked = {
  ...pair, output: 5,
  gears: [gear(12, 12, 12), gear(24, 12, 12), gear(24, 24, 12), gear(12, 24, 12),
    gear(12, 12, 12, 1), gear(18, 12, 12, 1), gear(24, 12, 12, 1)],
  meshes: [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6]],
};
// A 1-mesh lower route opposes a 2-mesh upper route. Use small upper radii
// so the intermediate peg contacts both endpoints without overlap.
locked.gears.splice(4, 3, gear(12, 12, 6, 1), gear(18, 12, 6, 1), gear(24, 12, 6, 1));

test('a coherent four-gear loop turns, with tooth and gap phases at every contact', () => {
  const inspected = inspectMachine(JSON.stringify(square));
  assert.equal(inspected.ok, true, inspected.errors.join(', '));
  assert.equal(inspected.stats.ratio, '1/1');
  for (const [left, right] of square.meshes) {
    const a = square.gears[left], b = square.gears[right];
    const angle = Math.atan2(b.y - a.y, b.x - a.x) / (2 * Math.PI);
    const phaseSum = a.teeth * angle + b.teeth * (angle + 0.5)
      - (inspected.phase_quarters[left] + inspected.phase_quarters[right]) / 4;
    assert.equal(((phaseSum % 1) + 1) % 1, 0.5);
  }
});

for (const [name, edit, message] of [
  ['id', m => { m.id = 'a005'; }, /file name/],
  ['missing fields', m => { delete m.input; }, /exactly/],
  ['extra fields', m => { m.spec = limits; }, /exactly/],
  ['title injection', m => { m.title = '<svg>'; }, /title/],
  ['plain-looking URL', m => { m.title = 'visit bad.example'; }, /title/],
  ['title bidi', m => { m.title = 'Lab\u202e'; }, /title/],
  ['title too long', m => { m.title = 'a'.repeat(61); }, /title/],
  ['empty title', m => { m.title = ''; }, /title/],
  ['empty train', m => { m.gears = []; }, /2 to 16/],
  ['oversized train', m => { m.gears = Array(17).fill(m.gears[0]); }, /2 to 16/],
  ['malformed gear', m => { m.gears[0] = [8, 8, 8, 0]; }, /gear 0.*exactly/],
  ['extra gear metadata', m => { m.gears[0].ratio = 32; }, /gear 0.*exactly/],
  ['fractional teeth', m => { m.gears[0].teeth = 8.5; }, /integer/],
  ['out-of-range teeth', m => { m.gears[0].teeth = 49; }, /4 to 48/],
  ['negative peg', m => { m.gears[0].x = -1; }, /0 to 160/],
  ['layer outside format', m => { m.gears[0].layer = 2; }, /layer.*0 or 1/],
  ['missing input gear', m => { m.input = 2; }, /input/],
  ['colocated input and output', m => { m.output = 0; }, /different gears/],
  ['same axle at input and output', m => { m.gears[1] = gear(8, 8, 4, 1); m.meshes = []; }, /different axles/],
  ['declared same peg on same layer', m => { m.gears.push(gear(8, 8, 4)); }, /same peg and layer/],
  ['non-array meshes', m => { m.meshes = {}; }, /meshes must/],
  ['too many meshes', m => { m.meshes = Array(121).fill([0, 1]); }, /120/],
  ['extra mesh fields', m => { m.meshes = [[0, 1, 2]]; }, /mesh 0/],
  ['self mesh', m => { m.meshes = [[0, 0]]; }, /different gear indices/],
  ['mesh out of range', m => { m.meshes = [[0, 2]]; }, /gear indices/],
  ['mesh duplicate reversed', m => { m.meshes.push([1, 0]); }, /already declared/],
  ['mesh across layers', m => { m.gears[1].layer = 1; }, /same layer/],
  ['diagonal exact tangency', m => { m.gears = [gear(8, 8, 6), gear(11, 12, 4)]; }, /horizontal or vertical/],
  ['false mesh at one peg too far', m => { m.gears[1].x += 1; }, /distance/],
  ['undeclared contact', m => { m.meshes = []; }, /touch.*declare/],
  ['overlapping pitch discs', m => { m.meshes = []; m.gears[1].x -= 1; }, /collide/],
  ['floating gear', m => { m.gears.push(gear(21, 8)); }, /is not driven/],
  ['branch filler', m => { m.gears.push(gear(8, 14, 4)); m.meshes.push([0, 2]); }, /shortest drive route/],
  ['axle swap filler', m => { m.gears.push(gear(8, 8, 4, 1)); }, /shortest drive route/],
  ['rim beyond edge', m => { m.gears[0].y = 3; m.gears[1].y = 3; }, /outside the board/],
  ['gear counts as string', m => { m.gears[0].teeth = '8'; }, /whole-number/],
]) {
  test('rejects ' + name, () => {
    const result = check(change(edit));
    assert.equal(result.ok, false);
    assert.match(result.errors[0], message);
  });
}

test('rejects an inconsistent compound loop even when every contact and axle is real', () => {
  const result = check(locked);
  assert.equal(result.ok, false);
  assert.match(result.errors[0], /locked/);
});

test('enforces the item gear-count, board, fraction magnitude and direction separately', () => {
  const cases = [
    [square, { max_gears: 3 }, /allows at most 3 gears/],
    [pair, { max_width: 15 }, /outside the board/],
    [pair, { max_height: 11 }, /outside the board/],
    [pair, { target_num: -3 }, /requires -3\/1/],
    [pair, { target_num: 2 }, /requires 2\/1/],
    [pair, { target_den: 0 }, /item spec/],
    [pair, { target_num: -4, target_den: 2 }, /item spec/],
  ];
  for (const [data, override, reason] of cases) {
    const result = check(data, { spec: { ...limits, ...override } });
    assert.equal(result.ok, false);
    assert.match(result.errors[0], reason);
  }
});

test('strict JSON refuses ambiguous keys, rounded numbers and exhausted parse budgets', () => {
  const raw = JSON.stringify(pair);
  for (const [text, reason] of [
    ['null', /object/], ['', /JSON/], [raw + '\ntrue', /trailing/],
    [raw.replace('"id":', '"id":"a007","i\\u0064":'), /duplicate key/],
    [raw.replace('"id":', '"__proto__":{},"id":'), /forbidden key/],
    [raw.replace('"teeth":8', '"teeth":8.000000000000000001'), /integer/],
    [raw.replace('"teeth":8', '"teeth":8e-999'), /integer/],
    [raw.replace('"x":8', '"x":-0'), /integer/],
    ['['.repeat(100) + ']'.repeat(100), /nesting/],
    [raw.padEnd(4097, ' '), /too large to verify/],
    [raw.replace('"title":', '"title":"\\ud800","other":'), /exactly|title/],
  ]) assert.match(checkGear(text, { expectedId: pair.id, spec: limits }).errors[0], reason);
  assert.equal(checkGear(raw.padEnd(4096, ' '), { expectedId: pair.id, spec: limits }).ok, true);
});

test('duplicates ignore all board isometries, ordering, global layer swap and swapped drive ends', () => {
  const matrix = [[1, 0, 0, 1], [1, 0, 0, -1], [-1, 0, 0, 1], [-1, 0, 0, -1],
    [0, 1, 1, 0], [0, 1, -1, 0], [0, -1, 1, 0], [0, -1, -1, 0]];
  const original = {
    ...pair, output: 3,
    gears: [gear(20, 20, 8), gear(26, 20, 4), gear(26, 20, 8, 1), gear(26, 14, 4, 1)],
    meshes: [[0, 1], [2, 3]],
  };
  const existing = [{ name: 'a001.json', key: fingerprint(original) }];
  for (const [a, b, c, d] of matrix) {
    const turned = {
      ...original, title: 'Renamed drive', input: 0, output: 3,
      gears: original.gears.toReversed().map(g => gear(a*g.x + b*g.y + 75, c*g.x + d*g.y + 75, g.teeth, 1 - g.layer)),
      meshes: [[1, 0], [3, 2]],
    };
    assert.match(check(turned, { spec: { ...limits, target_num: 1, target_den: 4 }, existing }).errors[0], /copies a001/);
  }
  const different = change(m => { m.gears[3].y = 20; m.gears[3].x = 32; }, original);
  assert.notEqual(fingerprint(different), existing[0].key);
  assert.notEqual(fingerprint(change(m => { m.gears[3].teeth = 6; }, original)), existing[0].key);
});

// Independent oracle for small objects: geometric distances via hypot on the
// small lattice, all-pairs path lengths via Floyd–Warshall, and brute-force
// integer angular velocities. No traversal, rational arithmetic or fingerprint
// code is shared with the implementation.
function oracle(machine) {
  const { gears, meshes, input, output } = machine;
  if (gears[input].x === gears[output].x && gears[input].y === gears[output].y) return false;
  const n = gears.length;
  const distances = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => i === j ? 0 : Infinity));
  const relations = [];
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    const a = gears[i], b = gears[j];
    const distance = Math.hypot(a.x - b.x, a.y - b.y);
    const mesh = meshes.some(([left, right]) => left === i && right === j);
    const axle = distance === 0 && a.layer !== b.layer;
    if (a.layer === b.layer) {
      if (distance < (a.teeth + b.teeth) / 2) return false;
      if (mesh !== (distance === (a.teeth + b.teeth) / 2)) return false;
      if (mesh && a.x !== b.x && a.y !== b.y) return false;
    } else if (mesh) return false;
    if (mesh || axle) {
      distances[i][j] = distances[j][i] = 1;
      relations.push([i, j, mesh ? a.teeth : 1, mesh ? -b.teeth : 1]);
    }
  }
  for (let k = 0; k < n; k++) for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    distances[i][j] = Math.min(distances[i][j], distances[i][k] + distances[k][j]);
  }
  const route = distances[input][output];
  if (!Number.isFinite(route) || distances.some((_, i) => distances[input][i] + distances[i][output] !== route)) return false;

  // Here teeth are 4 or 8 and n <= 4. Input 8 makes all valid speeds
  // integer and 64 bounds their absolute values, even if doubled three times.
  const assigned = Array(n);
  assigned[input] = 8;
  function brute(i) {
    if (i === n) return assigned[output];
    if (i === input) return brute(i + 1);
    for (let v = -64; v <= 64; v++) {
      if (v === 0) continue;
      assigned[i] = v;
      const viable = relations.every(([a, b, p, q]) => assigned[a] === undefined || assigned[b] === undefined || assigned[a] * p === assigned[b] * q);
      if (viable) {
        const solution = brute(i + 1);
        if (solution !== undefined) return solution;
      }
    }
    assigned[i] = undefined;
  }
  return brute(0) ?? false;
}

test('independent oracle agrees on 480 deterministic small gear trains', () => {
  let state = 29493014;
  const next = n => { state = (Math.imul(state, 1664525) + 1013904223) >>> 0; return (state >>> 16) % n; };
  let accepted = 0;
  let rejected = 0;
  for (let i = 0; i < 480; i++) {
    const n = 2 + next(3);
    const gears = [gear(30, 30, 4 + 4 * next(2))];
    for (let j = 1; j < n; j++) {
      const last = gears.at(-1);
      const teeth = 4 + 4 * next(2);
      const step = (teeth + last.teeth) / 2;
      const kind = next(5);
      gears.push(kind === 0 ? gear(last.x, last.y, teeth, 1 - last.layer)
        : gear(last.x + (kind < 3 ? step + (i % 6 === 0) : 0), last.y + (kind >= 3 ? step : 0), teeth, last.layer));
    }
    const meshes = [];
    for (let j = 0; j < n; j++) for (let k = j + 1; k < n; k++) {
      const a = gears[j], b = gears[k];
      if (a.layer === b.layer && (Math.hypot(a.x - b.x, a.y - b.y) === (a.teeth + b.teeth)/2) !== (i % 11 === 0 && j === 0 && k === 1)) meshes.push([j, k]);
    }
    const sample = { ...pair, gears, meshes, output: n - 1 };
    const expected = oracle(sample);
    const actual = inspectMachine(JSON.stringify(sample));
    assert.equal(actual.ok, expected !== false, JSON.stringify({ sample, actual, expected }));
    if (actual.ok) {
      accepted++;
      const [num, den] = actual.stats.ratio.split('/').map(Number);
      assert.equal(num * 8, expected * den, JSON.stringify(sample));
    } else rejected++;
  }
  assert.ok(accepted >= 100 && rejected >= 100, JSON.stringify({ accepted, rejected }));
});

test('the catalogue comparison budget rejects overflow rather than accepting', () => {
  const existing = Array.from({ length: 121 }, (_, i) => ({ name: String(i), key: 'spare' }));
  assert.match(check(pair, { existing }).errors[0], /too large to verify/);
});

test('an odd-tooth mesh on an odd-radius board boundary is exact', () => {
  const data = { ...pair, gears: [gear(6, 6, 11), gear(15, 6, 7)] };
  const result = inspectMachine(JSON.stringify(data));
  assert.equal(result.ok, true, result.errors.join(', '));
  assert.equal(result.stats.ratio, '-11/7');
  assert.equal(result.stats.width, 18);
  assert.equal(result.stats.height, 11);
});

test('rejects equal-direction drive paths with unequal exact magnitudes', () => {
  const train = {
    ...pair,
    gears: [gear(14, 14, 12), gear(26, 14, 12), gear(14, 14, 18, 1), gear(26, 14, 6, 1)],
    meshes: [[0, 1], [2, 3]],
  };
  assert.match(check(train).errors[0], /locked/);
});

test('rejects a mechanically consistent long bypass around a direct mesh', () => {
  const result = check({ ...square, output: 1 });
  assert.match(result.errors[0], /shortest drive route/);
});
