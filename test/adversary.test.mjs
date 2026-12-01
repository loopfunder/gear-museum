// Built from the format, independently of the original cross-check.
// Enumerate all simple drive paths. For mounting, try tooth phases directly
// against the two facing contact points. These small fixtures need no solver.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, truncateSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { checkGear, checkSlot, fingerprint, inspectMachine, loadSpec, validateSpec } from '../tools/desk-check/gear.mjs';
import { evaluateGate } from '../tools/desk-check/gate.mjs';

const fullBoard = { max_width: 160, max_height: 160, max_gears: 16 };
const target = (n, d = 1) => ({ ...fullBoard, target_num: n, target_den: d });
// Physical-limit fixtures intentionally use the smallest configurable quality floor.
const fixtureSpec = n => ({ ...target(n), quality: {
  min_engaged: 2, min_sizes: 1, min_corners: 0, min_shared: 0, min_distance: 1,
} });
const gear = (x, y, teeth, layer = 0) => ({ x, y, teeth, layer });
const machine = (gears, meshes, output = gears.length - 1) =>
  ({ id: 'a004', title: 'A', gears, meshes, input: 0, output });
const pair = () => machine([gear(4, 4, 8), gear(10, 4, 4)], [[0, 1]]);
const sameFraction = ([a, b], [c, d]) => a * d === b * c;
const inRange = (value, min, max) => Number.isSafeInteger(value) && min <= value && value <= max;

function toothAligned(a, b, pa, pb) {
  // In quarter-turns, each gear sees the contact along opposite bearings.
  const face = a.x < b.x ? 0 : a.y < b.y ? 1 : a.x > b.x ? 2 : 3;
  const left = face * a.teeth - pa;
  const right = ((face + 2) % 4) * b.teeth - pb;
  return ((left + right) % 4 + 4) % 4 === 2;
}

function canMount(gears, meshes, phases = []) {
  if (phases.length === gears.length) return true;
  const i = phases.length;
  for (let p = 0; p < 4; p++) {
    const matches = meshes.every(([a, b]) => {
      if (b === i && a < i) return toothAligned(gears[a], gears[b], phases[a], p);
      if (a === i && b < i) return toothAligned(gears[a], gears[b], p, phases[b]);
      return true;
    });
    if (matches && canMount(gears, meshes, [...phases, p])) return true;
  }
  return false;
}

function judge({ gears, meshes, input, output }, spec) {
  const n = gears.length;
  const index = i => inRange(i, 0, n - 1);
  if (!inRange(n, 2, spec.max_gears) || !index(input) || !index(output)) return null;
  if (gears[input].x === gears[output].x && gears[input].y === gears[output].y) return null;
  for (const { x, y, teeth, layer } of gears) {
    if (!inRange(teeth, 4, 48) || !inRange(layer, 0, 1)
      || !inRange(x, teeth / 2, spec.max_width - teeth / 2)
      || !inRange(y, teeth / 2, spec.max_height - teeth / 2)) return null;
  }
  if (!inRange(meshes.length, 1, 120)
    || meshes.some(p => p.length !== 2 || !p.every(index) || p[0] === p[1])) return null;
  const links = Array.from({ length: n }, () => []);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < i; j++) {
      const a = gears[i], b = gears[j];
      const distance = Math.hypot(a.x - b.x, a.y - b.y);
      const contact = (a.teeth + b.teeth) / 2;
      const axle = distance === 0 && a.layer !== b.layer;
      const tangent = distance === contact && a.layer === b.layer;
      const declarations = meshes.filter(p => p.includes(i) && p.includes(j)).length;
      if (declarations !== Number(tangent) || (a.layer === b.layer && distance < contact)
        || (tangent && a.x !== b.x && a.y !== b.y)) return null;
      if (axle || tangent) {
        links[i].push([j, axle ? 1n : -BigInt(a.teeth), axle ? 1n : BigInt(b.teeth)]);
        links[j].push([i, axle ? 1n : -BigInt(b.teeth), axle ? 1n : BigInt(a.teeth)]);
      }
    }
  }

  const rates = new Map();
  const routes = [];
  function visit(i, route, num, den) {
    if (rates.has(i) && !sameFraction(rates.get(i), [num, den])) return false;
    rates.set(i, [num, den]);
    if (i === output) routes.push(route);
    for (const [j, mul, div] of links[i]) {
      if (!route.includes(j) && !visit(j, [...route, j], num * mul, den * div)) return false;
    }
    return true;
  }
  if (!visit(input, [input], 1n, 1n) || rates.size !== n) return null;
  // Also test closing an edge into the source, including cycles attached at a single peg.
  for (const [i, neighbors] of links.entries()) {
    const [num, den] = rates.get(i);
    if (neighbors.some(([j, mul, div]) => !sameFraction([num * mul, den * div], rates.get(j)))) return null;
  }
  const shortest = Math.min(...routes.map(r => r.length));
  const used = new Set(routes.filter(r => r.length === shortest).flat());
  if (used.size !== n || !canMount(gears, meshes)) return null;
  return rates;
}

function shuffleMachine(m, random) {
  const order = m.gears.map((_, i) => i);
  for (let i = order.length - 1; i > 0; i--) {
    const j = random(i + 1);
    [order[i], order[j]] = [order[j], order[i]];
  }
  const remap = i => order.indexOf(i);
  const swap = random(2), flipX = random(2), flipY = random(2), flipLayer = random(2);
  return { ...m, gears: order.map(i => {
    const g = m.gears[i];
    let [x, y] = swap ? [g.y, g.x] : [g.x, g.y];
    return gear(flipX ? 160 - x : x, flipY ? 160 - y : y, g.teeth, g.layer ^ flipLayer);
  }), meshes: m.meshes.map(p => (random(2) ? [...p].reverse() : p).map(remap)),
  input: remap(m.input), output: remap(m.output) };
}

test('independent exhaustive path and tooth-phase judgement on 2400 generated layouts', t => {
  let state = 40361;
  const random = n => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return Math.floor(state * n / 2 ** 32);
  };
  let accepted = 0, wrongTarget = 0, invalid = 0;
  const seen = new Set();
  for (let k = 0; k < 2400; k++) {
    const a = 5 + 2 * random(9), b = 5 + 2 * random(9), c = 5 + 2 * random(9);
    const x = 30 + random(14), y = 30 + random(14);
    const s = (a + b) / 2, r = (b + c) / 2;
    let m;
    switch (k % 5) {
      case 0: // Opposite corners of a closed square with two equal-length routes.
        m = machine([gear(x,y,a), gear(x+s,y,b), gear(x+s,y+s,a), gear(x,y+s,b)],
          [[0,1],[1,2],[2,3],[3,0]], 2); break;
      case 1: // Two parallel mesh paths joined by rigid axles at both ends.
        m = machine([gear(x,y,a), gear(x+s,y,b), gear(x,y,a,1), gear(x+s,y,b,1)],
          [[0,1],[2,3]], 3); break;
      case 2: // A three-stage train crossing layers twice.
        m = machine([gear(x,y,a), gear(x+s,y,b), gear(x+s,y,b,1),
          gear(x+s,y+r,c,1), gear(x+s,y+r,c), gear(x+s+r,y+r,b)], [[0,1],[2,3],[4,5]]); break;
      case 3:
        m = machine([gear(x,y,a), gear(x+s,y,b), gear(x+s+r,y,c)], [[0,1],[1,2]]); break;
      default:
        m = machine([gear(x,y,a), gear(x+s,y,b)], [[0,1]]);
    }
    m = shuffleMachine(m, random);
    switch (Math.floor(k / 5) % 10) {
      case 0: m.gears[0].x++; break;
      case 1: m.meshes.pop(); break;
      case 2: m.gears[0].layer ^= 1; break;
      case 3: m.output = random(m.gears.length); break;
      case 4: m.gears[0].teeth += 2; break;
    }
    const raw = JSON.stringify(m);
    seen.add(raw);
    const rates = judge(m, fullBoard);
    const actual = inspectMachine(raw);
    assert.equal(actual.ok, Boolean(rates), 'geometry/motion case ' + k);
    if (!rates) { invalid++; continue; }
    for (const [i, rate] of rates) assert.ok(sameFraction(rate, actual.rates[i].split('/').map(BigInt)));
    for (const [i, j] of m.meshes) assert.ok(toothAligned(m.gears[i], m.gears[j], actual.phase_quarters[i], actual.phase_quarters[j]));
    const [num, den] = rates.get(m.output);
    let u = num < 0n ? -num : num, v = den;
    while (v) [u, v] = [v, u % v];
    const spec = target(Number(num / u) * (k % 3 ? 1 : -1), Number(den / u));
    const expected = sameFraction([num, den], [BigInt(spec.target_num), BigInt(spec.target_den)]);
    assert.equal(checkGear(raw, { spec }).ok, expected, 'target case ' + k);
    if (expected) accepted++; else wrongTarget++;
  }
  assert.ok(seen.size >= 2300 && accepted > 500 && invalid > 500 && wrongTarget > 200);
  t.diagnostic(`${seen.size} distinct files, ${accepted} accepted, ${wrongTarget} wrong target, ${invalid} invalid mechanics`);
});

const encode = m => JSON.stringify(m);
const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const scratch = t => {
  const dir = mkdtempSync(join(tmpdir(), 'gear-audit-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
};

test('field, integer-token, collection and physical limits on both sides', () => {
  const raw = encode(pair());
  const valid = (m, spec = target(-2)) => {
    const result = checkGear(encode(m), { spec, expectedId: m.id });
    assert.equal(result.ok, true, result.errors.join(' '));
  };
  for (const id of ['a001', 'a120']) valid({ ...pair(), id });
  for (const title of ['0', "9 A',-z", 'Z'.repeat(60)]) valid({ ...pair(), title });
  for (const [field, invalid] of [
    ['id', ['a000', 'a121', 'A001', 'a004\n', 'a04']],
    ['title', ['', 'X'.repeat(61), ' A', 'A ', '-A', 'A\tB', 'a\u007f', 'A😀']],
    ['input', [-1, 2, 1, true]], ['output', [-1, 2, 0, '1']],
    ['meshes', [null, [], [[1]], [[0,1,1]], [[1,1]], [[-1,1]], [[2,0]], [[0,1],[1,0]]]],
    ['gears', [[], [gear(4,4,8)], Array(17).fill(gear(4,4,8))]],
  ]) {
    for (const v of invalid) assert.equal(inspectMachine(encode({ ...pair(), [field]: v })).ok, false, field);
  }
  for (const field of Object.keys(pair())) {
    const m = pair();
    delete m[field];
    assert.equal(inspectMachine(encode(m)).ok, false, field);
  }
  for (const field of Object.keys(pair().gears[0])) {
    const m = pair();
    delete m.gears[0][field];
    assert.equal(inspectMachine(encode(m)).ok, false, field);
  }
  for (const [field, values] of [['x',[-1,0,3,160,161]], ['y',[-1,0,3,160,161]],
    ['layer',[-1,2,null]], ['teeth',[3,49,4.5]]]) {
    for (const v of values) {
      const m = pair();
      m.gears[0][field] = v;
      assert.equal(inspectMachine(encode(m)).ok, false, field);
    }
  }
  const min = machine([gear(2,2,4,1),gear(6,2,4,1)], [[0,1]]);
  valid(min, { ...target(-1), max_gears: 2, max_width: 8, max_height: 4 });
  valid(machine([gear(2,2,4),gear(2,6,4)],[[0,1]]), { ...target(-1), max_width: 4, max_height: 8 });
  const max = machine([gear(88,136,48),gear(136,136,48)],[[0,1]]);
  valid(max, target(-1));
  for (const field of ['max_width', 'max_height']) assert.equal(checkGear(encode(max), { spec: { ...target(-1), [field]:159 } }).ok, false);
  valid({ ...pair(), gears: pair().gears.toReversed(), input: 1, output: 0 });
  const line = machine(Array.from({ length: 16 }, (_, i) => gear(2 + 4*i,2,4)), Array.from({ length: 15 }, (_, i) => [i,i+1]));
  valid(line, target(-1));
  assert.equal(checkGear(encode(line), { spec: { ...target(-1), max_gears: 15 } }).ok, false);
  const allPairs = line.gears.flatMap((_, i) => Array.from({length:i}, (__, j) => [j,i]));
  for (const count of [120,121]) {
    const m = { ...line, meshes: [...allPairs, [0,1]].slice(0,count) };
    const reason = inspectMachine(encode(m)).errors[0];
    assert.match(reason, count === 120 ? /meshing/ : /at most 120/);
  }
  assert.equal(inspectMachine(raw.padEnd(4095)).ok, true);
  assert.equal(inspectMachine(raw.padEnd(4096)).ok, true);
  assert.equal(inspectMachine(raw.padEnd(4097)).ok, false);
  for (const text of ['\ufeff'+raw, raw+'\0', '[]', '\n', '{}{}', '[1,]', raw.slice(0,-1),
    raw.replace('"id"', '"id":"a001","i\\u0064"'), raw.replace('"x":4','"x":0,"x":4'),
    ...['__proto__','constructor','prototype'].map(k => raw.replace('"id"', '"'+k+'":0,"id"')),
    ...['4.0','4e0','-0','04','+4','9007199254740993','1e999','null'].map(v => raw.replace('"x":4','"x":'+v)),
    raw.replace('"x":4','"x":[0]'), '['.repeat(2048) + ']'.repeat(2048)]) {
    assert.equal(inspectMachine(text).ok, false);
  }
  assert.equal(inspectMachine(raw.replace('"id"', '"i\\u0064"')).ok, true);
});

test('base parameters include their numerical endpoints and exclude their neighbors', () => {
  for (const [field, good, bad] of [
    ['max_width',[4,160],[3,161]], ['max_height',[4,160],[3,161]],
    ['max_gears',[2,16],[1,17]], ['target_num',[-2147483647,2147483647],[0,-2147483648,2147483648]],
    ['target_den',[1,2147483647],[-1,0,2147483648]],
  ]) {
    for (const value of good) assert.equal(validateSpec({ ...target(1), [field]: value }), null, field);
    for (const value of bad) assert.ok(validateSpec({ ...target(1), [field]: value }), field);
    const short = target(-1);
    delete short[field];
    assert.ok(validateSpec(short));
  }
  assert.ok(validateSpec({ ...target(-2), extra: false }));
  assert.ok(validateSpec(target(-4,2)));
});

test('each seed is recognized in all 16 orientations with new labels, reversed ordering and ports', () => {
  for (const id of ['a001','a002','a003']) {
    const original = JSON.parse(read('machines/'+id+'.json'));
    const originalSpec = JSON.parse(read('desk/items/'+id+'.json')).spec;
    const reverse = target(Math.sign(originalSpec.target_num) * originalSpec.target_den, Math.abs(originalSpec.target_num));
    const existing = [{ name: id, key: fingerprint(original) }];
    const index = i => original.gears.length - 1 - i;
    for (let mask = 0; mask < 16; mask++) {
      const gears = original.gears.toReversed().map(g => {
        const [x,y] = mask & 1 ? [g.y,g.x] : [g.x,g.y];
        return gear(77 + (mask & 2 ? -x : x), 79 + (mask & 4 ? -y : y), g.teeth, g.layer ^ (mask >> 3));
      });
      const copy = { id: 'a120', title: 'Renamed', gears, meshes: original.meshes.toReversed().map(([a,b]) => [index(b),index(a)]),
        input: index(original.output), output: index(original.input) };
      assert.match(checkGear(encode(copy), { spec: reverse, existing }).errors[0], /copies/);
    }
  }
});

test('a passive wheel on a drive port does not distinguish two exhibited drives', () => {
  const m = pair();
  m.gears.push(gear(4,4,6,1));
  m.input = 2;
  const existing = [{ name: 'pair', key: fingerprint(pair()) }];
  assert.equal(checkGear(encode(m), { spec: target(-2) }).ok, true, 'unique drive with a port wheel');
  assert.match(checkGear(encode(m), { spec: target(-2), existing }).errors[0] ?? '', /copies/);
});

test('trusted item loading rejects ambiguous keys, rounded limits and undecodable bytes', t => {
  const dir = scratch(t);
  const path = join(dir,'a004.json');
  const raw = encode({ item_id:'a004', slot_path:'machines/a004.json', spec: fixtureSpec(-2) });
  for (const bad of [raw.replace('"max_width":160','"max_width":4,"max_width":160'),
    raw.replace('"target_num":-2','"target_num":-2.00000000000000000001'),
    Buffer.concat([Buffer.from('{"brief":"'), Buffer.from([0xff]), Buffer.from('",'+raw.slice(1))])]) {
    writeFileSync(path,bad);
    assert.throws(() => loadSpec(dir,'a004'));
  }
  writeFileSync(path,raw);
  assert.deepEqual(loadSpec(dir,'a004'),fixtureSpec(-2));
});

test('the slot verdict refuses a merged comparison entry outside its own item limits', t => {
  const dir = scratch(t);
  const existingDir = join(dir,'machines');
  mkdirSync(existingDir);
  const specsDir = join(dir, 'items');
  mkdirSync(specsDir);
  writeFileSync(join(dir, 'legacy.json'), '[]');
  const specFile = (id,spec) => writeFileSync(join(specsDir,id+'.json'),encode({ item_id:id,slot_path:'machines/'+id+'.json',spec }));
  specFile('a004',fixtureSpec(-2));
  specFile('a001',fixtureSpec(1));
  writeFileSync(join(existingDir,'a001.json'),encode({ ...pair(),id:'a001',gears:[gear(16,16,12),gear(25,16,6)] }));
  const result = checkSlot({ text: encode(pair()),itemId:'a004',specsDir,existingDir });
  assert.equal(result.accepted,false);
  assert.match(result.reason,/a001/);
});

test('the gate budgets its change list and binds a desk removal to the named item', () => {
  const project = JSON.parse(read('desk/project.json'));
  const git = { existsOnBase: () => true, entryAt: () => null };
  const check = (nameStatus,headRef) => evaluateGate({project,nameStatus,git,pr:{
    authorId:String(project.desk_bot_id),headRepo:'test/museum',baseRepo:'test/museum',headRef,
  }});
  assert.match(check('M\0file\0'.repeat(600),'').reason, /too large to verify/);
  for (const ref of ['desk/remove-a004-deadbeef']) {
    assert.equal(check('D\0machines/a004.json\0',ref).ok,true);
  }
  for (const ref of ['desk/remove-a004','desk/remove-a004-abc','desk/remove-a040-deadbeef','desk/remove-a0040-deadbeef','desk/remove-other-deadbeef']) {
    assert.equal(check('D\0machines/a004.json\0',ref).ok,false);
  }
});

test('direct inspection with supplied item data returns a verdict for malformed specs', () => {
  for (const spec of [null, {}, { ...target(-2),max_width: "160" }, { ...target(-2), target_den: null }]) {
    const result = inspectMachine(encode(pair()), { spec });
    assert.equal(result.ok, false);
    assert.match(result.errors[0], /item spec/);
  }
});

test('duplicate field errors stay on one line even for escaped control characters', () => {
  const result = inspectMachine('{"a\\nb":1,"a\\nb":2}');
  assert.match(result.errors[0], /duplicate key/);
  assert.doesNotMatch(result.errors[0], /[\r\n]/);
});

test('the CLI judges full-size machines with a full comparison catalogue and bounded binary input', t => {
  const root = scratch(t);
  const specs = join(root, 'items');
  const existing = join(root, 'machines');
  mkdirSync(specs);
  mkdirSync(existing);
  writeFileSync(join(root, 'legacy.json'), '[]');
  const file = join(root, 'submission.json');
  const gate = join(root, 'gate.json');
  writeFileSync(gate, encode({ kind:'add', path:'machines/a120.json', item_id:'a120', file:'submission.json' }));
  for (let i = 1; i <= 120; i++) {
    const id = 'a' + String(i).padStart(3, '0');
    const gears = [gear(4,4,8)];
    const meshes = [];
    for (let j = 1; j < 16; j++) {
      const last = gears.at(-1);
      const teeth = j <= 7 && ((i >> (j-1)) & 1) ? 6 : 4;
      const span = (last.teeth + teeth) / 2;
      const vertical = i === 120 && j % 2 === 0;
      gears.push(gear(last.x + (vertical ? 0 : span), last.y + (vertical ? span : 0), teeth));
      meshes.push([j-1,j]);
    }
    const m = { ...machine(gears,meshes), id };
    writeFileSync(join(specs,id+'.json'),encode({ item_id:id, slot_path:'machines/'+id+'.json', spec:fixtureSpec(-2) }));
    writeFileSync(i === 120 ? file : join(existing,id+'.json'),encode(m).padEnd(4096));
  }
  const script = fileURLToPath(new URL('../tools/desk-check/gear.mjs',import.meta.url));
  function run(status, reason) {
    const result = spawnSync(process.execPath,[script,'--gate',gate,'--out',root,'--existing',existing,'--specs',specs],
      { encoding:'utf8', timeout:20_000 });
    assert.ifError(result.error);
    assert.equal(result.status,status,result.stderr + result.stdout);
    assert.match(result.stdout,reason);
    assert.equal(JSON.parse(readFileSync(join(root,'verdict.json'))).accepted,status === 0);
  }
  run(0,/ACCEPTED: a120 .*16 gears.*ratio -2\/1/);
  for (const [bytes, reason] of [
    [Buffer.from([0xc0,0xaf]),/UTF-8/], [Buffer.from([0xed,0xa0,0x80]),/UTF-8/],
    [Buffer.from([0xe2,0x82]),/UTF-8/], [Buffer.from([0xef,0xbb,0xbf,0x7b]),/byte order/],
    [Buffer.from([0x7b,0,0x7d]),/NUL/], [Buffer.alloc(0),/empty/],
    [Buffer.from('['.repeat(2048)+']'.repeat(2048)),/nesting/],
    [Buffer.alloc(4097,32),/too large to verify/],
  ]) {
    writeFileSync(file,bytes);
    run(1,reason);
  }
  truncateSync(file,64 * 1024 * 1024);
  run(1,/too large to verify/);
});

test('a rescaled train or engaged serial idlers are distinct under the documented copy rule', () => {
  const existing = [{ name: 'pair', key: fingerprint(pair()) }];
  for (const m of [
    machine([gear(8,8,16), gear(20,8,8)], [[0,1]]),
    machine([gear(4,4,8),gear(10,4,4),gear(14,4,4),gear(18,4,4)], [[0,1],[1,2],[2,3]]),
  ]) assert.equal(checkGear(encode(m), { spec:target(-2), existing }).ok,true);
});

test('outermost legal pegs and the final input or output index are usable', () => {
  const gears = Array.from({ length: 16 }, (_, i) => gear(158-4*i,158,4,1));
  const meshes = Array.from({ length: 15 }, (_, i) => [i+1,i]);
  for (const ports of [{input:15,output:0},{input:0,output:15}]) {
    const m = { ...machine(gears,meshes), ...ports };
    assert.equal(checkGear(encode(m), { spec: target(-1) }).ok,true);
    const over = structuredClone(m);
    over.gears[0].x++;
    assert.match(checkGear(encode(over), { spec: target(-1) }).errors[0], /outside the board/);
  }
});
