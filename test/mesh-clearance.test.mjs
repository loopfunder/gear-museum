import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { sceneBounds } from '../tools/remix/lib.mjs';
import { BENCH_LAYOUT, placeGear } from '../src/shared-viewer.js';
import {
  GEAR_SPECS, STARTER_TRAIN, buildTrainLayout, getGearSpec,
  computeMeshedPlacement, pitchCenterDistance,
} from '../src/gear-playground-math.js';

const read = (id) => JSON.parse(readFileSync(new URL('../parts/' + id + '/part.gltf', import.meta.url)));
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-6,
  'expected ' + actual + ' to equal ' + expected);

test('curated exhibits have separated footprints after centering and yaw', () => {
  // Apply the same center offset as the shared bench viewer, then measure the
  // rotated vertices. Rotating the corners of a bounding box overstates a wheel.
  const footprints = [];
  const ids = new Set([...Object.keys(BENCH_LAYOUT), 'k015', 'k017', 'k021', 'k026', 'k030']);
  for (const id of ids) {
    const gltf = read(id);
    const { position, rotationY } = placeGear({ id });
    const { min, max } = sceneBounds(gltf);
    const scene = gltf.scenes[gltf.scene ?? 0];
    const centered = gltf.nodes.push({
      translation: [-(min[0] + max[0]) / 2, -min[1], -(min[2] + max[2]) / 2],
      children: scene.nodes,
    }) - 1;
    scene.nodes = [gltf.nodes.push({
      translation: position,
      rotation: [0, Math.sin(rotationY / 2), 0, Math.cos(rotationY / 2)],
      children: [centered],
    }) - 1];
    const bounds = sceneBounds(gltf);
    near(bounds.min[1], 0);
    for (const other of footprints) {
      assert.ok([0, 2].some((k) => bounds.max[k] + 0.002 < other.min[k]
          || other.max[k] + 0.002 < bounds.min[k]),
        id + ' shares bench space with ' + other.id);
    }
    footprints.push({ id, ...bounds });
  }
});

test('playground uses the published rotor groups and seats extracted hubs on the thrust collar', () => {
  for (const spec of GEAR_SPECS) {
    const gltf = read(spec.sourceId);
    const scene = gltf.scenes[gltf.scene ?? 0];
    const animated = new Set(gltf.animations.flatMap((a) => a.channels.map((c) => c.target.node)));
    for (const name of spec.rotatingNodes) {
      const i = gltf.nodes.findIndex((n) => n.name === name);
      assert.ok(animated.has(i) && scene.nodes.includes(i), 'missing animated rotor ' + name);
      if (spec.extractNode) {
        const pos = gltf.nodes[i].translation;
        near(pos[0] + spec.recenterOffset[0], 0);
        near(pos[2] + spec.recenterOffset[2], 0);
        scene.nodes = [i];
        near(sceneBounds(gltf).min[1] + spec.recenterOffset[1], spec.collarHeight);
      }
    }
  }
});

test('profile shifts set working centers without changing tooth ratios or the 96 mm matched pair', () => {
  const [driver, middle, output] = buildTrainLayout(STARTER_TRAIN);
  near(middle.x - driver.x, 0.0734);
  near(output.x - middle.x, 0.112);
  near(output.speedRatio, 0.375);
  const pair = computeMeshedPlacement({ spec: getGearSpec('k003-16t') }, getGearSpec('k003-32t'));
  near(pair.distance, 0.096);
});

test('identical helical gears alternate hands and unlike helices are visibly separated', () => {
  for (const id of ['k004', 'k005']) {
    const spec = getGearSpec(id);
    const second = computeMeshedPlacement({ spec }, spec);
    const third = computeMeshedPlacement({ spec, ...second }, spec);
    assert.equal(second.mirrorZ, true);
    assert.equal(third.mirrorZ, false);
    assert.equal(second.comparison, false);
    for (const other of GEAR_SPECS.filter((s) => s.helixDeg !== spec.helixDeg)) {
      const pair = computeMeshedPlacement({ spec }, other);
      assert.equal(pair.comparison, true);
      assert.ok(pair.distance > pitchCenterDistance(spec, other) + 0.008);
    }
  }
});
