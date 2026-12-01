#!/usr/bin/env node
// Regenerate the three seed records and 30 fixed work items.
import { mkdirSync, writeFileSync } from 'node:fs';

const dir = new URL('../../desk/items/', import.meta.url);
const warm = [[-2, 1], [-3, 2], [-5, 4], [-4, 3], [-5, 3], [-7, 3], [-7, 4], [-7, 5], [-9, 4], [-11, 5]];
const primes = [23, 19, 17, 13, 11];
const compound = [];
const advanced = [];
for (const [i, p] of primes.entries()) {
  for (const [j, q] of primes.entries()) {
    if (j <= i) continue;
    compound.push([p * q, 15]);
    for (const r of primes.slice(j + 1)) advanced.push([-p * q * r, 105]);
  }
}

mkdirSync(dir, { recursive: true });
let next = 1;

function writeItem(title, points, width, height, gears, [num, den], tip) {
  const id = `a${String(next++).padStart(3, '0')}`;
  const slot = `machines/${id}.json`;
  const spec = { max_width: width, max_height: height, max_gears: gears, target_num: num, target_den: den };
  const direction = num > 0 ? 'same direction' : 'opposite direction';
  const brief = [
    `Design an original machine for ${slot}. The output must turn at exactly ${Math.abs(num)}/${den} as fast as the input, in the ${direction}.`,
    `Use at most ${gears} gears on a ${width} by ${height} peg board. ${tip}`,
    `Follow docs/FORMAT.md and run node tools/desk-check/local.mjs ${slot}.`,
  ].join('\n\n');
  const item = {
    item_id: id, title, brief, acceptance: 'The check prints ACCEPTED for the assigned file and exact signed ratio.',
    points, slot_path: slot, check_kind: 'auto', depends_on: [], spec,
  };
  writeFileSync(new URL(`${id}.json`, dir), `${JSON.stringify(item, null, 2)}\n`);
}

writeItem('The Brass Quartet', 0, 54, 54, 4, [1, 1], 'Museum seed.');
writeItem('The Copper Elbow', 0, 70, 70, 4, [6, 1], 'Museum seed.');
writeItem('The Long Walk', 0, 76, 76, 5, [23, 27], 'Museum seed.');
for (const ratio of warm) writeItem('A warm-up', 10, 48, 40, 4, ratio, 'Start with a single pair on one layer.');
for (const ratio of compound) writeItem('Compound drive', 20, 104, 88, 8, ratio, 'Factor the ratio across two meshes and use a shared axle.');
for (const ratio of advanced) writeItem('Three-stage drive', 30, 160, 160, 16, ratio, 'Split the target into at least three meshing stages. A shared axle can change the active layer.');
