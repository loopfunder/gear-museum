#!/usr/bin/env node
// Deterministic verifier for a two-layer peg-board train. All geometry is
// doubled integer arithmetic, and all angular velocities are BigInt fractions.
import { closeSync, constants, fstatSync, openSync, readFileSync, readSync, readdirSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { decodeUtf8, finish, readBoundedFile, summary } from './lib/common.mjs';
import { parseStrictJson } from './lib/strict-json.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const LIMITS = Object.freeze({ bytes: 4096, gears: 16, board: 160, meshes: 120 });
const ID = /^a(?:00[1-9]|0[1-9][0-9]|1[01][0-9]|120)(?![\s\S])$/;
const machineFile = (name) => name.endsWith('.json') && ID.test(name.slice(0, -5));
const MAX_SLOTS = 120;

class InvalidMachine extends Error {}
function requireRule(condition, message) {
  if (!condition) throw new InvalidMachine(message);
}
const exactKeys = (value, keys) => value && typeof value === 'object' && !Array.isArray(value)
  && Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));
const integer = (value, min, max) => Number.isSafeInteger(value) && value >= min && value <= max;

function parseMachine(text, expectedId) {
  requireRule(typeof text === 'string', 'file must be UTF-8 JSON text');
  // The length guard keeps byte counting itself bounded for programmatic callers.
  requireRule(text.length <= LIMITS.bytes && Buffer.byteLength(text) <= LIMITS.bytes,
    'file is too large to verify; use at most 4096 UTF-8 bytes');
  let data;
  try {
    data = parseStrictJson(text, { maxDepth: 3, maxLength: LIMITS.bytes, integersOnly: true });
  } catch (error) {
    throw new InvalidMachine(`invalid machine JSON: ${error.message}`);
  }
  requireRule(data && typeof data === 'object' && !Array.isArray(data), 'file must be a JSON object');
  requireRule(exactKeys(data, ['id', 'title', 'input', 'output', 'gears', 'meshes']),
    'file needs exactly these fields: id, title, input, output, gears, meshes');
  const { id, title, input, output, gears, meshes } = data;
  requireRule(typeof id === 'string' && ID.test(id), 'id must be a001 to a120');
  requireRule(expectedId === undefined || id === expectedId, `id must equal the file name (${expectedId})`);
  requireRule(typeof title === 'string' && title.length <= 60 && title.trim() === title
    && /^[A-Za-z0-9][A-Za-z0-9 ',\-]*$/.test(title),
  'title must be 1 to 60 characters, starting with a letter or digit; use ASCII letters, digits, spaces, apostrophes, commas or hyphens');
  requireRule(Array.isArray(gears) && integer(gears.length, 2, LIMITS.gears), 'gears must list 2 to 16 gears');
  for (const [i, gear] of gears.entries()) {
    requireRule(exactKeys(gear, ['x', 'y', 'teeth', 'layer']), `gear ${i} needs exactly x, y, teeth and layer`);
    requireRule(integer(gear.x, 0, LIMITS.board) && integer(gear.y, 0, LIMITS.board),
      `gear ${i}: x and y must be whole-number pegs from 0 to 160`);
    requireRule(integer(gear.teeth, 4, 48), `gear ${i}: teeth must be a whole-number count from 4 to 48`);
    requireRule(integer(gear.layer, 0, 1), `gear ${i}: layer must be 0 or 1`);
  }
  requireRule(integer(input, 0, gears.length - 1), 'input must be an index into gears (starting at 0)');
  requireRule(integer(output, 0, gears.length - 1), 'output must be an index into gears (starting at 0)');
  requireRule(input !== output, 'input and output must be different gears');
  requireRule(gears[input].x !== gears[output].x || gears[input].y !== gears[output].y,
    'input and output must be on different axles');
  requireRule(Array.isArray(meshes) && meshes.length <= LIMITS.meshes, 'meshes must be an array of at most 120 pairs');
  return data;
}

// Euclid on at most 84 bits for any velocity (fifteen factors of up to 48).
// The item ratio is at most 31 bits. 200 remainders exceed either worst case.
function gcd(a, b) {
  if (a < 0n) a = -a;
  for (let i = 0; i < 200; i++) {
    if (b === 0n) return a;
    [a, b] = [b, a % b];
  }
  throw new InvalidMachine('fraction is too large to verify');
}

export function validateSpec(spec) {
  const fields = ['max_width', 'max_height', 'max_gears', 'target_num', 'target_den'];
  if (!exactKeys(spec, fields) && !exactKeys(spec, [...fields, 'quality'])) {
    return 'item spec needs exactly max_width, max_height, max_gears, target_num and target_den';
  }
  if (!integer(spec.max_width, 4, LIMITS.board) || !integer(spec.max_height, 4, LIMITS.board)
    || !integer(spec.max_gears, 2, LIMITS.gears)) return 'item spec has invalid board or gear limits';
  const { target_num: num, target_den: den } = spec;
  if (!integer(num, -2147483647, 2147483647) || num === 0 || !integer(den, 1, 2147483647)
    || gcd(BigInt(num), BigInt(den)) !== 1n) return 'item spec target must be a reduced nonzero signed fraction';
  if (spec.quality !== undefined) {
    const q = spec.quality;
    if (!exactKeys(q, ['min_engaged', 'min_sizes', 'min_corners', 'min_shared', 'min_distance'])
      || !integer(q.min_engaged, 2, spec.max_gears) || !integer(q.min_sizes, 1, spec.max_gears)
      || !integer(q.min_corners, 0, spec.max_gears) || !integer(q.min_shared, 0, spec.max_gears >> 1)
      || !integer(q.min_distance, 1, 100)) return 'item spec has invalid quality limits';
  }
  return null;
}

function buildGraph({ gears, meshes }) {
  const n = gears.length;
  const declared = new Set();
  const key = (a, b) => Math.min(a, b) * n + Math.max(a, b);
  for (const [i, mesh] of meshes.entries()) {
    requireRule(Array.isArray(mesh) && mesh.length === 2, `mesh ${i} must contain exactly two gear indices`);
    const [a, b] = mesh;
    requireRule(integer(a, 0, n - 1) && integer(b, 0, n - 1) && a !== b,
      `mesh ${i} needs two different gear indices from 0 to ${n - 1}`);
    requireRule(!declared.has(key(a, b)), `mesh ${i}: gears ${a} and ${b} are already declared`);
    declared.add(key(a, b));
  }
  const graph = Array.from(gears, () => []);
  let axleCount = n;
  // At most 120 unordered pairs, including all unclaimed contacts.
  for (let i = 0; i < n; i++) {
    const a = gears[i];
    for (let j = i + 1; j < n; j++) {
      const b = gears[j];
      const label = `gears ${i} and ${j}`;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const sameLayer = a.layer === b.layer;
      const mesh = declared.has(key(i, j));
      const samePeg = dx === 0 && dy === 0;
      requireRule(!sameLayer || !samePeg, `${label} occupy the same peg and layer; move one`);
      if (!sameLayer) {
        requireRule(!mesh, `${label} must be on the same layer to mesh`);
        if (samePeg) {
          axleCount--;
          graph[i].push({ to: j, num: 1, den: 1 });
          graph[j].push({ to: i, num: 1, den: 1 });
        }
        continue;
      }
      const distance2 = 4 * (dx * dx + dy * dy);
      const sum = a.teeth + b.teeth;
      requireRule(distance2 >= sum * sum, `${label} collide; separate their pitch circles`);
      const tangent = distance2 === sum * sum;
      if (mesh) {
        requireRule(tangent, `${label} are declared as meshing; move their pegs to distance ${sum / 2}`);
        requireRule(dx === 0 || dy === 0, `${label} mesh diagonally; use a horizontal or vertical contact`);
        const bearing = dx > 0 ? 0 : dy > 0 ? 1 : dx < 0 ? 2 : 3;
        // In quarter tooth pitches, phase[i] + phase[j] equals this
        // constant modulo 4, so one tooth faces the other gear's gap.
        const phase = (sum * bearing + 2 * b.teeth + 2) % 4;
        graph[i].push({ to: j, num: -a.teeth, den: b.teeth, phase });
        graph[j].push({ to: i, num: -b.teeth, den: a.teeth, phase });
      } else {
        requireRule(!tangent, `${label} touch; declare the mesh and align the pegs, or separate them`);
      }
    }
  }
  return { graph, axleCount };
}

function walk(graph, start, withRates) {
  const distances = graph.map(() => Infinity);
  distances[start] = 0;
  const rates = [];
  if (withRates) rates[start] = [1n, 1n];
  const queue = [start];
  // A vertex is enqueued once. The graph has <=16 vertices and <=240 directed edges.
  for (let head = 0; head < queue.length; head++) {
    const from = queue[head];
    for (const { to, num, den } of graph[from]) {
      if (withRates) {
        const n = rates[from][0] * BigInt(num);
        const d = rates[from][1] * BigInt(den);
        if (rates[to]) {
          requireRule(n * rates[to][1] === d * rates[to][0],
            `train is locked: gears ${from} and ${to} get conflicting speeds or directions; remove or redesign a closed route`);
        } else {
          const divisor = gcd(n, d);
          rates[to] = [n / divisor, d / divisor];
        }
      }
      if (distances[to] === Infinity) {
        distances[to] = distances[from] + 1;
        queue.push(to);
      }
    }
  }
  return { distances, rates };
}

function mountPhases(graph) {
  const phases = graph.map(() => undefined);
  for (let start = 0; start < graph.length; start++) {
    if (phases[start] !== undefined) continue;
    phases[start] = 0;
    const queue = [start];
    for (let head = 0; head < queue.length; head++) {
      const from = queue[head];
      for (const { to, phase } of graph[from]) {
        if (phase === undefined) continue; // Each gear can be mounted at its own angle on a shared axle.
        const mounted = (phase - phases[from] + 4) % 4;
        if (phases[to] === undefined) {
          phases[to] = mounted;
          queue.push(to);
        }
        // Consistency is guaranteed here. Meshes preserve tooth parity, and
        // the speed check has ruled out odd mesh cycles. On an even cycle the
        // phase constants sum to 0 mod 4: the even number of parity terms
        // cancels and the total vertical peg travel is even on a closed walk.
      }
    }
  }
  return phases;
}

export function inspectMachine(text, { expectedId, spec } = {}) {
  try {
    if (spec !== undefined) {
      const invalid = validateSpec(spec);
      if (invalid) throw new InvalidMachine(invalid);
    }
    const machine = parseMachine(text, expectedId);
    const { gears, meshes, input, output } = machine;
    const maxWidth = spec?.max_width ?? LIMITS.board;
    const maxHeight = spec?.max_height ?? LIMITS.board;
    const maxGears = spec?.max_gears ?? LIMITS.gears;
    requireRule(gears.length <= maxGears, `machine has ${gears.length} gears; this item allows at most ${maxGears} gears`);
    const extents = gears.map(({ x, y, teeth }, i) => {
      const bounds = [2*x - teeth, 2*y - teeth, 2*x + teeth, 2*y + teeth];
      requireRule(bounds[0] >= 0 && bounds[1] >= 0 && bounds[2] <= 2*maxWidth && bounds[3] <= 2*maxHeight,
        `gear ${i} extends outside the board (0 to ${maxWidth} horizontally, 0 to ${maxHeight} vertically); move its peg or use a smaller gear`);
      return bounds;
    });
    const { graph, axleCount } = buildGraph(machine);
    requireRule(meshes.length > 0, 'add at least one meshing pair; a gear is not driven from input');
    const { distances: fromInput, rates } = walk(graph, input, true);
    const { distances: fromOutput } = walk(graph, output, false);
    for (let i = 0; i < gears.length; i++) {
      requireRule(Number.isFinite(fromInput[i]), `gear ${i} is not driven from input; connect it or remove it`);
      requireRule(fromInput[i] + fromOutput[i] === fromInput[output],
        `gear ${i} is outside every shortest drive route; remove it or make it part of a shortest input-to-output route`);
    }
    const phase_quarters = mountPhases(graph);
    const [numerator, denominator] = rates[output];
    const ratio = `${numerator}/${denominator}`;
    if (spec) {
      requireRule(numerator === BigInt(spec.target_num) && denominator === BigInt(spec.target_den),
        `output turns at ${ratio} per input turn; this item requires ${spec.target_num}/${spec.target_den}`);
    }
    const width = (Math.max(...extents.map((e) => e[2])) - Math.min(...extents.map((e) => e[0]))) / 2;
    const height = (Math.max(...extents.map((e) => e[3])) - Math.min(...extents.map((e) => e[1]))) / 2;
    return {
      ok: true, errors: [], machine, phase_quarters,
      rates: rates.map(([n, d]) => `${n}/${d}`),
      stats: { gear_count: gears.length, axle_count: axleCount, mesh_count: meshes.length, width, height, ratio },
    };
  } catch (error) {
    if (!(error instanceof InvalidMachine)) throw error;
    return { ok: false, errors: [error.message], stats: null };
  }
}

// Contact and axle relationships are determined by the sorted gear records.
// Normalize both layer orders and all 8 square-grid isometries, discarding
// real-world board padding, metadata, gear order, and drive port choices.
export function fingerprint(machine) {
  // A wheel used only to attach a drive port to an axle contributes no mesh.
  const engaged = new Set(machine.meshes.flat());
  const gears = machine.gears.filter((_, i) => engaged.has(i));
  let best;
  for (const swapXY of [false, true]) {
    for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
      const coords = gears.map(({ x, y }) => [sx * (swapXY ? y : x), sy * (swapXY ? x : y)]);
      const left = Math.min(...coords.map(([x]) => x));
      const top = Math.min(...coords.map(([, y]) => y));
      for (const swapLayers of [0, 1]) {
        const key = coords.map(([x, y], i) =>
          `${x - left},${y - top},${gears[i].layer ^ swapLayers},${gears[i].teeth}`).sort().join(';');
        if (best === undefined || key < best) best = key;
      }
    }
  }
  return best;
}

// Use only wheels in real contacts. Up to 16 wheels, 120 meshes and 120
// center distances. All four measurements ignore passive port caps.
export function driveProfile({ gears, meshes }) {
  const bearings = gears.map(() => new Set());
  for (const [a, b] of meshes) {
    const axis = gears[a].x === gears[b].x ? 'v' : 'h';
    bearings[a].add(axis);
    bearings[b].add(axis);
  }
  const wheels = gears.filter((_, i) => bearings[i].size);
  const pegs = new Map();
  for (const [i, gear] of gears.entries()) {
    if (!bearings[i].size) continue;
    const key = gear.x + ',' + gear.y;
    const peg = pegs.get(key) ?? { axes: new Set(), wheels: 0, contacts: 0 };
    for (const axis of bearings[i]) peg.axes.add(axis);
    peg.wheels++;
    pegs.set(key, peg);
  }
  for (const pair of meshes) for (const i of pair) {
    const gear = gears[i];
    pegs.get(gear.x + ',' + gear.y).contacts++;
  }
  const shapes = new Map();
  let corners = 0, shared = 0;
  for (const peg of pegs.values()) {
    if (peg.axes.size === 2) corners++;
    if (peg.wheels === 2) shared++;
    const key = [peg.axes.size, peg.wheels, peg.contacts].join('/');
    shapes.set(key, (shapes.get(key) ?? 0) + 1);
  }
  const teeth = wheels.map(g => g.teeth);
  const spans = [];
  for (const [i, a] of wheels.entries()) {
    for (let j = 0; j < i; j++) spans.push(Math.hypot(a.x - wheels[j].x, a.y - wheels[j].y));
  }
  const normalize = values => {
    const max = Math.max(...values);
    return values.map(value => value / max).sort((a, b) => a - b);
  };
  // For a simple train, recover its chain from physical links, independent
  // of array order and drive ports. Branches are compared by the peg profile.
  const neighbors = gears.map(() => []);
  function link(i, j) { neighbors[i].push(j); neighbors[j].push(i); }
  for (const [i, j] of meshes) link(i, j);
  for (let i = 0; i < gears.length; i++) for (let j = 0; j < i; j++) {
    if (bearings[i].size && bearings[j].size && gears[i].x === gears[j].x && gears[i].y === gears[j].y) link(i, j);
  }
  let route = null, wheelOrder = null;
  const end = neighbors.findIndex(edges => edges.length === 1);
  if (end >= 0 && neighbors.every(edges => edges.length <= 2)) {
    route = [];
    wheelOrder = [];
    let previous = -1, here = end;
    while (route.length < wheels.length) {
      wheelOrder.push(gears[here].teeth);
      const next = neighbors[here].find(i => i !== previous);
      if (next === undefined) break;
      const a = gears[here], b = gears[next];
      route.push(a.layer !== b.layer ? 4 : b.x > a.x ? 0 : b.y > a.y ? 1 : b.x < a.x ? 2 : 3);
      previous = here;
      here = next;
    }
  }
  return { engaged: wheels.length, sizes: new Set(teeth).size, corners, shared,
    pegs: pegs.size, route, wheelOrder, shapes, teeth: normalize(teeth), spans: normalize(spans) };
}

// Compare local drive structure and two scale-free distributions. Sampling
// 32 fixed quantiles bounds each comparison independent of the layout.
export function driveDistance(a, b) {
  let common = 0;
  for (const [shape, count] of a.shapes) common += Math.min(count, b.shapes.get(shape) ?? 0);
  const topology = 1 - common / Math.max(a.pegs, b.pegs);
  function difference(left, right) {
    let sum = 0;
    for (let i = 0; i < 32; i++) {
      const q = (i + 0.5) / 32;
      sum += Math.abs(left[Math.floor(q * left.length)] - right[Math.floor(q * right.length)]);
    }
    return sum / 32;
  }
  let routing = topology, oneWheelEdit = false;
  if (a.route && b.route) {
    const length = Math.max(a.route.length, b.route.length);
    routing = 1;
    for (const reversed of [false, true]) {
      const path = reversed ? a.route.toReversed() : a.route;
      const teeth = reversed ? a.wheelOrder.toReversed() : a.wheelOrder;
      for (const reverseB of [false, true]) {
        const other = reverseB ? b.route.toReversed() : b.route;
        const sizes = reverseB ? b.wheelOrder.toReversed() : b.wheelOrder;
        let sizeError = Math.abs(teeth.length - sizes.length);
        const proportions = new Map();
        for (let i = 0; i < Math.min(teeth.length, sizes.length); i++) {
          sizeError += Math.abs(teeth[i] - sizes[i]) / Math.max(teeth[i], sizes[i]);
          const proportion = teeth[i] / sizes[i];
          proportions.set(proportion, (proportions.get(proportion) ?? 0) + 1);
        }
        sizeError /= length + 1;
        for (const sign of [-1, 1]) for (let turn = 0; turn < 4; turn++) {
          let misses = Math.abs(path.length - other.length);
          for (let i = 0; i < Math.min(path.length, other.length); i++) {
            const direction = path[i] === 4 ? 4 : (4 + sign * path[i] + turn) % 4;
            if (direction !== other[i]) misses++;
          }
          if (!misses && Math.max(...proportions.values()) >= teeth.length - 1) oneWheelEdit = true;
          routing = Math.min(routing, (misses / length + sizeError) / 2);
        }
      }
    }
  } else if (a.route || b.route) routing = 1;
  const score = 25 * topology + 45 * routing + 15 * difference(a.teeth, b.teeth) + 15 * difference(a.spans, b.spans);
  return oneWheelEdit ? Math.min(2, score) : score;
}

const measures = { engaged: 'meshing wheels', sizes: 'engaged tooth sizes',
  corners: 'pegs turning a corner', shared: 'shared working axles' };

function floorFailure(profile, quality) {
  for (const [key, label] of Object.entries(measures)) {
    const min = quality['min_' + key];
    if (profile[key] < min) return `${profile[key]} ${label}, this slot needs at least ${min} (add ${min - profile[key]})`;
  }
}

export function checkGear(text, { expectedId, spec, existing = [] } = {}) {
  if (spec === undefined) return { ok: false, errors: ['item spec is required'], stats: null };
  const result = inspectMachine(text, { expectedId, spec });
  if (!result.ok) return result;
  if (existing.length > MAX_SLOTS) return { ok: false, errors: ['catalogue is too large to verify'], stats: null };
  const key = fingerprint(result.machine);
  const duplicate = existing.find((entry) => entry.key === key);
  if (duplicate) {
    const minimum = Math.max(spec.quality?.min_distance ?? 0, duplicate.minDistance ?? 0);
    const detail = minimum ? ` (distance 0, need at least ${minimum})` : '';
    return { ok: false, errors: [`this machine copies ${duplicate.name}${detail}; design a different train`], stats: null };
  }
  if (spec.quality) {
    const profile = driveProfile(result.machine);
    let reason = floorFailure(profile, spec.quality);
    if (!reason) for (const peer of existing) {
      if (!peer.profile) throw new Error('catalogue comparison needs a drive profile');
      const distance = driveDistance(profile, peer.profile);
      const minimum = Math.max(spec.quality.min_distance, peer.minDistance ?? 0);
      if (distance < minimum) {
        reason = `distance to ${peer.name} is ${(Math.floor(distance * 100) / 100).toFixed(2)} of 100, need at least ${minimum}; change the route, stage layout or wheel proportions`;
        break;
      }
    }
    if (reason) return { ok: false, errors: [reason], stats: null };
  }
  return result;
}

export function loadSpec(dir, id) {
  if (typeof id !== 'string' || !ID.test(id)) throw new Error('invalid item id; use a001 to a120');
  let item;
  try {
    const decoded = decodeUtf8(readBoundedFile(join(dir, `${id}.json`), 16384));
    if (decoded.reason) throw new Error(decoded.reason);
    item = parseStrictJson(decoded.text, { integersOnly: true });
  } catch (error) {
    throw new Error(`cannot read desk/items/${id}.json; choose an item with a valid base-branch spec (${error.message})`);
  }
  if (item?.item_id !== id || item.slot_path !== `machines/${id}.json`) {
    throw new Error(`desk/items/${id}.json must match its item id and slot path`);
  }
  const invalid = validateSpec(item.spec);
  if (invalid) throw new Error(`desk/items/${id}.json: ${invalid}`);
  if (!item.spec.quality) throw new Error(`desk/items/${id}.json needs quality limits`);
  return item.spec;
}

export function readMachineText(path) {
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    if (!fstatSync(fd).isFile()) throw new Error('machine must be a regular file');
    const bytes = Buffer.alloc(LIMITS.bytes + 1);
    let length = 0;
    while (length < bytes.length) {
      const read = readSync(fd, bytes, length, bytes.length - length, null);
      if (read === 0) break;
      length += read;
    }
    if (length > LIMITS.bytes) throw new Error('file is too large to verify; use at most 4096 UTF-8 bytes');
    if (length === 0) throw new Error('file is empty');
    const { text, reason } = decodeUtf8(bytes.subarray(0, length));
    if (reason) throw new Error(reason);
    return text;
  } finally {
    closeSync(fd);
  }
}

function legacyIds(specsDir) {
  const bytes = readBoundedFile(join(specsDir, '..', 'legacy.json'), 4096);
  const decoded = decodeUtf8(bytes);
  if (decoded.reason) throw new Error(decoded.reason);
  let ids;
  try {
    ids = parseStrictJson(decoded.text, { maxDepth: 1 });
  } catch (error) {
    throw new Error('invalid desk/legacy.json: ' + error.message);
  }
  if (!Array.isArray(ids) || ids.length > MAX_SLOTS || !ids.every(id => typeof id === 'string' && ID.test(id))
    || new Set(ids).size !== ids.length) throw new Error('invalid desk/legacy.json');
  return new Set(ids);
}

export function loadExistingKeys(dir, { skipName, specsDir, legacy = specsDir ? legacyIds(specsDir) : new Set() } = {}) {
  // This directory is from the base branch. Only the 120 legal slot names
  // can participate; a damaged merged entry stops the check, never weakens it.
  return readdirSync(dir).filter((name) => name !== skipName && machineFile(name)).sort().map((name) => {
    const expectedId = basename(name, '.json');
    const spec = specsDir ? loadSpec(specsDir, expectedId) : undefined;
    const result = inspectMachine(readMachineText(join(dir, name)), { expectedId, spec });
    if (!result.ok) throw new Error(`cannot compare machines/${name}: ${result.errors[0]}`);
    const profile = driveProfile(result.machine);
    const quality = legacy.has(expectedId) ? undefined : spec?.quality;
    const reason = quality && floorFailure(profile, quality);
    if (reason) throw new Error(`cannot compare machines/${name}: ${reason}`);
    return { name, key: fingerprint(result.machine), profile, minDistance: quality?.min_distance };
  });
}

export function statsSummary(id, stats) {
  const meshWord = stats.mesh_count === 1 ? 'mesh' : 'meshes';
  return `${id} (${stats.gear_count} gears, ${stats.axle_count} axles, ${stats.mesh_count} ${meshWord}, ${stats.width} x ${stats.height}, ratio ${stats.ratio})`;
}

export function checkSlot({ text, itemId, specsDir, existingDir, skipName }) {
  const verdict = { stage: 'gear', accepted: false, item_id: itemId };
  try {
    const spec = loadSpec(specsDir, itemId);
    const legacy = legacyIds(specsDir);
    const existing = loadExistingKeys(existingDir, { skipName, specsDir, legacy });
    // Only a readback of a previously installed machine may use its old floor.
    // A gated addition never supplies skipName, even for a retired slot ID.
    const historical = skipName === itemId + '.json' && legacy.has(itemId)
      && text === readMachineText(join(existingDir, skipName));
    const { quality, ...mechanics } = spec;
    const result = checkGear(text, { expectedId: itemId, spec: historical ? mechanics : spec, existing });
    if (!result.ok) return { ...verdict, reason: result.errors[0] };
    return { ...verdict, accepted: true, summary: statsSummary(itemId, result.stats), stats: result.stats };
  } catch (error) {
    return { ...verdict, reason: error.message };
  }
}

function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: { gate: { type: 'string' }, out: { type: 'string' }, id: { type: 'string' },
      existing: { type: 'string' }, specs: { type: 'string' } },
  });
  const out = values.out ? resolve(values.out) : null;
  let verdict;
  try {
    const existingDir = resolve(values.existing ?? join(ROOT, 'machines'));
    const specsDir = resolve(values.specs ?? join(ROOT, 'desk', 'items'));
    let [file] = positionals;
    let itemId = values.id ?? basename(file ?? '', '.json');
    if (values.gate) {
      const gate = JSON.parse(readFileSync(values.gate, 'utf8'));
      itemId = gate.item_id;
      if (typeof itemId !== 'string' || !ID.test(itemId) || gate.path !== `machines/${itemId}.json`) {
        throw new Error('gate.json must identify a legal machine slot');
      }
      if (gate.kind === 'remove') {
        verdict = { stage: 'gear', kind: 'remove', accepted: true, item_id: itemId,
          summary: `removal of ${gate.path} by the desk` };
      } else {
        if (gate.kind !== 'add') throw new Error('gate.json has an unknown kind');
        if (!values.existing || !values.specs) throw new Error('the check requires --existing and --specs from the base branch');
        if (gate.file !== 'submission.json') throw new Error('gate.json must identify the extracted submission.json');
        file = join(dirname(values.gate), gate.file);
      }
    }
    if (!verdict) {
      if (!file) throw new Error('usage: node tools/desk-check/gear.mjs <machine.json> [--id a004] [--existing machines] [--specs desk/items]');
      const skipName = !values.gate && resolve(file) === join(existingDir, `${itemId}.json`) ? basename(file) : undefined;
      verdict = checkSlot({ text: readMachineText(file), itemId, specsDir, existingDir, skipName });
    }
  } catch (error) {
    verdict = { stage: 'gear', accepted: false, reason: error.message };
  }
  if (verdict.accepted) summary(`### desk-check: ${verdict.summary} accepted`);
  process.exitCode = finish(out, verdict);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
