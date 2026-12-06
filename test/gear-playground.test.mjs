import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  GEAR_SPECS,
  SNAP_ANGLES_DEG,
  STARTER_TRAIN,
  angularVelocityRadPerSec,
  buildTrainLayout,
  computeMeshedPlacement,
  gearAngleAtTime,
  getGearSpec,
  hasGearCollision,
  pitchCenterDistance,
  pitchRadius,
  summarizeGearTrain,
} from '../src/gear-playground-math.js';
import {
  GLTFExporter,
  STLExporter,
  USDZExporter,
} from '../src/exporters.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const close = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps;

function mod2Pi(x) {
  const tau = 2 * Math.PI;
  return ((x % tau) + tau) % tau;
}

function makeFakeGearMesh(name = 'gear_test', tx = 0, tz = 0) {
  const verts = new Float32Array([
    0, 0, 0,   0.04, 0, 0,   0, 0.02, 0.04,
    0, 0, 0,   0, 0.02, 0.04, -0.04, 0, 0,
  ]);
  return {
    name,
    visible: true,
    isMesh: true,
    matrixWorld: {
      elements: [
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        tx, 0, tz, 1,
      ],
    },
    geometry: {
      attributes: {
        position: {
          count: 6,
          getX: (i) => verts[i * 3],
          getY: (i) => verts[i * 3 + 1],
          getZ: (i) => verts[i * 3 + 2],
        },
      },
    },
    material: {
      name: 'brushed_brass',
      color: { r: 0.78, g: 0.62, b: 0.28 },
      metalness: 0.85,
      roughness: 0.3,
    },
    children: [],
  };
}

test('pitchRadius and pitchCenterDistance match exact module-4 involute specifications', () => {
  const g12 = getGearSpec('k002');
  const g16 = getGearSpec('k003-16t');
  const g24 = getGearSpec('k001');
  const g32 = getGearSpec('k003-32t');

  assert.ok(close(pitchRadius(g12), 0.024));
  assert.ok(close(pitchRadius(g16), 0.032));
  assert.ok(close(pitchRadius(g24), 0.048));
  assert.ok(close(pitchRadius(g32), 0.064));

  // Center distance between 12T and 24T M4 gears = 24mm + 48mm = 72mm
  assert.ok(close(pitchCenterDistance(g12, g24), 0.072));
  // Center distance between 16T and 32T M4 gears = 32mm + 64mm = 96mm (matches k003/build.py!)
  assert.ok(close(pitchCenterDistance(g16, g32), 0.096));
  // Center distance between 24T and 32T M4 gears = 48mm + 64mm = 112mm
  assert.ok(close(pitchCenterDistance(g24, g32), 0.112));
});

test('meshed placement aligns tooth tips into opposing valleys at every snap angle and stays phase-locked during motion', () => {
  const parentSpec = getGearSpec('k001'); // 24T
  const childSpec = getGearSpec('k003-32t'); // 32T with baked pi/32 phase
  const parent = {
    id: 'gear-1',
    spec: parentSpec,
    x: 0.01,
    z: -0.02,
    initialAngle: 0.37,
    speedRatio: 1,
  };

  for (const angleDeg of SNAP_ANGLES_DEG) {
    const child = {
      id: 'gear-2',
      spec: childSpec,
      ...computeMeshedPlacement(parent, childSpec, angleDeg),
    };

    // Exact center-to-center pitch distance
    const d = Math.hypot(child.x - parent.x, child.z - parent.z);
    assert.ok(close(d, pitchCenterDistance(parentSpec, childSpec), 1e-5), `distance at ${angleDeg} deg`);

    // Exact counter-rotation ratio: -24/32 = -0.75
    assert.ok(close(child.speedRatio, -24 / 32), `ratio at ${angleDeg} deg`);

    // Phase lock check across multiple times t: p1(t) + p2(t) === pi (mod 2*pi)
    const phi = (angleDeg * Math.PI) / 180;
    for (const t of [0, 0.5, 2.35, 11.7]) {
      const th1 = gearAngleAtTime(parent, 24, t);
      const th2 = gearAngleAtTime(child, 24, t);
      const p1 = (phi - (th1 + parentSpec.meshPhaseOffset)) * parentSpec.teeth;
      const p2 = ((phi + Math.PI) - (th2 + childSpec.meshPhaseOffset)) * childSpec.teeth;
      const sum = mod2Pi(p1 + p2);
      assert.ok(close(sum, Math.PI, 1e-5), `phase mismatch at angle=${angleDeg}, t=${t}: sum=${sum}`);
    }
  }
});

test('3-gear starter train counter-rotates at exact ratios and reports accurate telemetry', () => {
  const train = buildTrainLayout(STARTER_TRAIN, { x: -0.095, z: 0 });
  assert.equal(train.length, 3);

  // 12T -> 24T -> 32T
  assert.equal(train[0].spec.teeth, 12);
  assert.equal(train[1].spec.teeth, 24);
  assert.equal(train[2].spec.teeth, 32);

  // Exact signed ratios: +1, -0.5, +0.375
  assert.ok(close(train[0].speedRatio, 1));
  assert.ok(close(train[1].speedRatio, -0.5));
  assert.ok(close(train[2].speedRatio, 12 / 32));

  // Angular velocities at 24 RPM: +24, -12, +9 RPM
  const w0 = angularVelocityRadPerSec(24, train[0].speedRatio);
  const w1 = angularVelocityRadPerSec(24, train[1].speedRatio);
  const w2 = angularVelocityRadPerSec(24, train[2].speedRatio);
  assert.ok(close(w1 / w0, -0.5));
  assert.ok(close(w2 / w1, -24 / 32));

  const summary = summarizeGearTrain(train, 24);
  assert.equal(summary.gearCount, 3);
  assert.equal(summary.totalTeeth, 68);
  assert.equal(summary.ratioText, '1 : 2.67');
  assert.ok(close(summary.outputRpm, 9.0));
  assert.equal(summary.chainText, '12T → 24T → 32T');

  // Collision check catches placing a new gear right on top of gear-1 from gear-2 at 180 deg
  const backOntoRoot = computeMeshedPlacement(train[1], getGearSpec('k002'), 180);
  assert.equal(
    hasGearCollision(backOntoRoot.x, backOntoRoot.z, pitchRadius(getGearSpec('k002')), train, train[1].id),
    true,
  );
  // 90 deg above gear-2 is clear
  const above = computeMeshedPlacement(train[1], getGearSpec('k002'), 90);
  assert.equal(
    hasGearCollision(above.x, above.z, pitchRadius(getGearSpec('k002')), train, train[1].id),
    false,
  );
});

test('gear train exporters produce valid binary GLB, USDZ, and STL payloads', async () => {
  const root = {
    name: 'gear_train_root',
    visible: true,
    children: [
      makeFakeGearMesh('gear_12t', -0.072, 0),
      makeFakeGearMesh('gear_24t', 0, 0),
    ],
  };

  const glb = new Uint8Array(await new GLTFExporter().parseAsync(root, { binary: true }));
  assert.equal(Buffer.from(glb.subarray(0, 4)).toString('ascii'), 'glTF');
  assert.ok(glb.byteLength > 200);

  const usdz = await new USDZExporter().parseAsync(root);
  assert.equal(usdz[0], 0x50);
  assert.equal(usdz[1], 0x4b);
  assert.equal(usdz[2], 0x03);
  assert.equal(usdz[3], 0x04);
  assert.match(Buffer.from(usdz).toString('utf8'), /#usda 1\.0/);

  const stl = new STLExporter().parse(root, { binary: true });
  const triCount = stl.getUint32(80, true);
  assert.equal(triCount, 4);
  assert.equal(stl.byteLength, 84 + triCount * 50);

  // Verify index.html exposes the playground tab and all 6 museum gears are defined
  const html = readFileSync(join(ROOT, 'index.html'), 'utf8');
  assert.match(html, /id="tab-playground"/);
  assert.equal(GEAR_SPECS.length, 6);
});
