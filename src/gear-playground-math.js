// Exact involute pitch-circle geometry, meshing phase, and real-time gear-train kinematics.

export const GEAR_SPECS = Object.freeze([
  {
    id: 'k002',
    sourceId: 'k002',
    title: 'High-Ratio Pinion 12T M4',
    shortLabel: '12T Pinion',
    teeth: 12,
    profileShift: 0.35,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: 0,
    rotatingNodes: ['k002_pinion_gear'],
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
    profileShift: 0.085,
    shaftRadius: 0.0089,
    collarHeight: 0.0065,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: 0,
    rotatingNodes: ['k003_pinion_16t'],
    extractNode: 'k003_pinion_16t',
    recenterOffset: [0.048, -0.010, 0],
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
    rotatingNodes: ['k001_spur_gear'],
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
    rotatingNodes: ['k005_herringbone_gear'],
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
    profileShift: -0.085,
    shaftRadius: 0.0109,
    collarHeight: 0.0065,
    moduleMm: 4,
    moduleM: 0.004,
    helixDeg: 0,
    meshPhaseOffset: Math.PI / 32,
    rotatingNodes: ['k003_bull_gear_32t'],
    extractNode: 'k003_bull_gear_32t',
    recenterOffset: [-0.048, -0.010, 0],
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

// The builders define profile shift in multiples of normal module. The
// outside radius includes the full tooth tip, including the shifted pinion.
export function tipRadius(spec) {
  return pitchRadius(spec) + (spec.moduleM || 0.004) * (1 + (spec.profileShift || 0));
}

// Compute child gear position and exact half-tooth meshing initial angle around parent gear.
// Polar angle phiDeg is measured counter-clockwise from +X when viewed from +Y:
//   x = parent.x + d * cos(phi)
//   z = parent.z - d * sin(phi)
export function computeMeshedPlacement(parentNode, childSpec, angleDeg = 0) {
  const phi = ((Number(angleDeg) || 0) * Math.PI) / 180;
  const parentSpec = parentNode.spec || parentNode;
  const nominal = pitchCenterDistance(parentSpec, childSpec);
  const shift = (parentSpec.profileShift || 0) + (childSpec.profileShift || 0);
  // Equal and opposite shifts on the original 16/32 pair cancel. Leave
  // clearance at the tips when the 12T pinion runs with an unshifted gear.
  const comparison = parentSpec.helixDeg !== childSpec.helixDeg;
  const mirrorZ = Boolean(!comparison && childSpec.helixDeg && !parentNode.mirrorZ);
  // A spur and a helix cannot share a contact line on parallel shafts.
  // Keep both available for side-by-side ratio studies with a visible gap.
  const dist = comparison
    ? tipRadius(parentSpec) + tipRadius(childSpec) + 0.002
    : nominal + Math.max(0, shift) * (childSpec.moduleM || 0.004);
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
    comparison,
    mirrorZ,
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
export function hasGearCollision(x, z, r, existingNodes, parentNodeId = null, clearance = 0.001) {
  for (const node of existingNodes || []) {
    if (!node || (parentNodeId !== null && node.id === parentNodeId)) continue;
    const otherR = tipRadius(node.spec || node);
    const dist = Math.hypot(x - node.x, z - node.z);
    if (dist < r + otherR + clearance) return true;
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
        mirrorZ: placed.mirrorZ,
        comparison: placed.comparison,
      });
    }
  }
  return nodes;
}
