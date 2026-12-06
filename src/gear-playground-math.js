// Exact involute pitch-circle geometry, meshing phase, and real-time gear-train kinematics.

export const GEAR_SPECS = Object.freeze([
  {
    id: 'k002',
    sourceId: 'k002',
    title: 'High-Ratio Pinion 12T M4',
    shortLabel: '12T Pinion',
    teeth: 12,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: 0,
    rotatingNodes: ['k002_pinion_gear', 'k002_splined_collar'],
    extractNode: null,
    recenterOffset: null,
    thumb: './thumbs/k002.jpg',
  },
  {
    id: 'k003-16t',
    sourceId: 'k003',
    title: 'Steel Spur Pinion 16T M4',
    shortLabel: '16T Steel',
    teeth: 16,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: 0,
    rotatingNodes: ['k003_pinion_16t'],
    extractNode: 'k003_pinion_16t',
    recenterOffset: [0.048, -0.0115, 0],
    thumb: './thumbs/k003.jpg',
  },
  {
    id: 'k004',
    sourceId: 'k004',
    title: 'Helical Gear 20T M4 (18°)',
    shortLabel: '20T Helical',
    teeth: 20,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 18,
    meshPhaseOffset: 0,
    rotatingNodes: ['k004_helical_gear'],
    extractNode: null,
    recenterOffset: null,
    thumb: './thumbs/k004.jpg',
  },
  {
    id: 'k001',
    sourceId: 'k001',
    title: 'Involute Spur Gear 24T M4',
    shortLabel: '24T Brass Spur',
    teeth: 24,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: 0,
    rotatingNodes: ['k001_spur_gear', 'k001_set_screw'],
    extractNode: null,
    recenterOffset: null,
    thumb: './thumbs/k001.jpg',
  },
  {
    id: 'k005',
    sourceId: 'k005',
    title: 'Herringbone Gear 24T M4 (20°)',
    shortLabel: '24T Herringbone',
    teeth: 24,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 20,
    meshPhaseOffset: 0,
    rotatingNodes: ['k005_herringbone_gear', 'k005_hub_bolts'],
    extractNode: null,
    recenterOffset: null,
    thumb: './thumbs/k005.jpg',
  },
  {
    id: 'k003-32t',
    sourceId: 'k003',
    title: 'Spoked Brass Bull Gear 32T M4',
    shortLabel: '32T Bull Gear',
    teeth: 32,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: Math.PI / 32,
    rotatingNodes: ['k003_bull_gear_32t'],
    extractNode: 'k003_bull_gear_32t',
    recenterOffset: [-0.048, -0.0115, 0],
    thumb: './thumbs/k003.jpg',
  },
]);

export const SNAP_ANGLES_DEG = Object.freeze([0, 45, 90, 135, 180, 225, 270, 315]);

export const STARTER_TRAIN = Object.freeze([
  { gearId: 'k002', parentIndex: -1, angleDeg: 0 },
  { gearId: 'k001', parentIndex: 0, angleDeg: 0 },
  { gearId: 'k003-32t', parentIndex: 1, angleDeg: 0 },
]);

export function getGearSpec(gearId) {
  return GEAR_SPECS.find((g) => g.id === gearId) || null;
}

// Transverse pitch radius in metres: r_pitch = (m_t * Z) / 2, where m_t = m_n / cos(helix)
export function pitchRadius(spec) {
  const m = Number(spec?.moduleM) || (Number(spec?.moduleMm) || 4) / 1000;
  const z = Math.max(1, Number(spec?.teeth) || 12);
  const helixRad = ((Number(spec?.helixDeg) || 0) * Math.PI) / 180;
  const mt = m / Math.cos(helixRad);
  return 0.5 * mt * z;
}

// Exact pitch-circle center-to-center meshing distance d = r_pitch_1 + r_pitch_2
export function pitchCenterDistance(specA, specB) {
  return pitchRadius(specA) + pitchRadius(specB);
}

// Compute child gear position and exact half-tooth meshing initial angle around parent gear.
// Polar angle phiDeg is measured counter-clockwise from +X when viewed from +Y:
//   x = parent.x + d * cos(phi)
//   z = parent.z - d * sin(phi)
export function computeMeshedPlacement(parentNode, childSpec, angleDeg = 0) {
  const phi = ((Number(angleDeg) || 0) * Math.PI) / 180;
  const parentSpec = parentNode.spec || parentNode;
  const dist = pitchCenterDistance(parentSpec, childSpec);
  const x = (Number(parentNode.x) || 0) + dist * Math.cos(phi);
  const z = (Number(parentNode.z) || 0) - dist * Math.sin(phi);

  const z1 = parentSpec.teeth;
  const z2 = childSpec.teeth;
  const m1 = Number(parentSpec.meshPhaseOffset) || 0;
  const m2 = Number(childSpec.meshPhaseOffset) || 0;
  const theta1 = Number(parentNode.initialAngle) || 0;

  // Enforce p1 + p2 === pi (mod 2*pi) at the contact line so parent tooth tip centers in child valley
  const initialAngle = (
    phi
    + Math.PI * (1 - 1 / z2)
    + (phi - theta1 - m1) * (z1 / z2)
    - m2
  );

  const parentSpeed = Number.isFinite(parentNode.speedRatio) ? parentNode.speedRatio : 1;
  const speedRatio = -parentSpeed * (z1 / z2);

  return {
    x: Number(x.toFixed(6)),
    z: Number(z.toFixed(6)),
    distance: dist,
    angleDeg: ((Number(angleDeg) || 0) % 360 + 360) % 360,
    initialAngle,
    speedRatio,
  };
}

// Compute angular velocity (rad/s) for a gear given root drive RPM and its signed speedRatio
export function angularVelocityRadPerSec(rootRpm, speedRatio = 1) {
  return ((Number(rootRpm) || 0) * 2 * Math.PI / 60) * (Number(speedRatio) || 0);
}

// Compute rotation angle (rad) at elapsed time t (seconds)
export function gearAngleAtTime(node, rootRpm, elapsedSec) {
  const omega = angularVelocityRadPerSec(rootRpm, node.speedRatio);
  return (Number(node.initialAngle) || 0) + omega * (Number(elapsedSec) || 0);
}

// Check if a candidate center (x, z) with radius r overlaps any existing gear other than its parent
export function hasGearCollision(x, z, r, existingNodes, parentNodeId = null, tolerance = 0.0025) {
  for (const node of existingNodes || []) {
    if (!node || (parentNodeId !== null && node.id === parentNodeId)) continue;
    const otherR = pitchRadius(node.spec || node);
    const dist = Math.hypot(x - node.x, z - node.z);
    if (dist < r + otherR - tolerance) return true;
  }
  return false;
}

// Compute summary metrics for the assembled gear train
export function summarizeGearTrain(nodes, rootRpm = 24) {
  const list = Array.isArray(nodes) ? nodes : [];
  if (list.length === 0) {
    return {
      gearCount: 0,
      totalTeeth: 0,
      inputRpm: Number(rootRpm) || 0,
      outputRpm: 0,
      overallRatio: 1,
      ratioText: '—',
      chainText: 'Empty workbench',
    };
  }
  const totalTeeth = list.reduce((sum, n) => sum + (n.spec?.teeth || 0), 0);
  const last = list[list.length - 1];
  const inRpm = Number(rootRpm) || 0;
  const outRpm = inRpm * last.speedRatio;
  const absOutRatio = Math.abs(last.speedRatio);
  const ratioValue = absOutRatio > 1e-9 ? (1 / absOutRatio) : 0;
  const ratioText = list.length === 1
    ? '1 : 1.00'
    : `1 : ${ratioValue.toFixed(2)}`;
  const chainText = list.map((n) => `${n.spec.teeth}T`).join(' → ');
  return {
    gearCount: list.length,
    totalTeeth,
    inputRpm: inRpm,
    outputRpm: outRpm,
    overallRatio: ratioValue,
    ratioText,
    chainText,
  };
}

// Build a complete train layout from a list of { gearId, parentIndex, angleDeg } specs
export function buildTrainLayout(entries, rootOffset = { x: 0, z: 0 }) {
  const nodes = [];
  for (let i = 0; i < entries.length; i++) {
    const e = entries[i];
    const spec = getGearSpec(e.gearId);
    if (!spec) continue;
    if (nodes.length === 0 || e.parentIndex < 0 || !nodes[e.parentIndex]) {
      nodes.push({
        id: `gear-${i + 1}`,
        parentId: null,
        spec,
        x: Number(rootOffset.x) || 0,
        z: Number(rootOffset.z) || 0,
        angleDeg: 0,
        initialAngle: 0,
        speedRatio: 1,
      });
    } else {
      const parent = nodes[e.parentIndex];
      const placed = computeMeshedPlacement(parent, spec, e.angleDeg);
      nodes.push({
        id: `gear-${i + 1}`,
        parentId: parent.id,
        spec,
        x: placed.x,
        z: placed.z,
        angleDeg: placed.angleDeg,
        initialAngle: placed.initialAngle,
        speedRatio: placed.speedRatio,
      });
    }
  }
  return nodes;
}
