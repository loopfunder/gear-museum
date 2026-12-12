// Interactive Meshed Gear Train Playground built on hb-viewer/v1 + Three.js GLTFLoader.
// Zero innerHTML, zero third-party CDNs, zero hand-written WebGL contexts.

import {
  GLTFExporter,
  STLExporter,
  USDZExporter,
  triggerBinaryDownload,
} from './exporters.js';
import {
  GEAR_SPECS,
  SNAP_ANGLES_DEG,
  STARTER_TRAIN,
  computeMeshedPlacement,
  gearAngleAtTime,
  getGearSpec,
  hasGearCollision,
  tipRadius,
  pitchRadius,
  summarizeGearTrain,
} from './gear-playground-math.js';

const VIEWER_URL = 'https://loopfunder.com/js/hb-viewer/v1/hb-viewer.js';
const GLTF_LOADER_URL = 'https://loopfunder.com/js/hb-viewer/v1/vendor/GLTFLoader.js';

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function fmtBytes(bytes) {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} B`;
}

const PLATE_TOP_Y = 0.013;

function buildWorkbenchBaseplate(THREE) {
  const base = new THREE.Group();
  base.name = 'gear_workbench_baseplate';

  const ironMat = new THREE.MeshStandardMaterial({
    name: 'cast_iron_housing',
    color: 0x2a2e35,
    roughness: 0.72,
    metalness: 0.55,
  });
  const slotMat = new THREE.MeshStandardMaterial({
    name: 'oxide_black_steel',
    color: 0x171a1f,
    roughness: 0.6,
    metalness: 0.65,
  });
  const brassMat = new THREE.MeshStandardMaterial({
    name: 'brushed_brass',
    color: 0xc89e48,
    roughness: 0.32,
    metalness: 0.85,
  });

  // Main machined cast-iron surface plate resting on studio bench (y = 0.001 .. 0.013)
  const plate = new THREE.Mesh(new THREE.BoxGeometry(0.52, 0.012, 0.38), ironMat);
  plate.name = 'workbench_plate';
  plate.position.set(0, 0.007, 0);
  plate.castShadow = true;
  plate.receiveShadow = true;
  base.add(plate);

  // Flush inlaid strips across the plate
  for (const z of [-0.11, 0, 0.11]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.00004, 0.008), slotMat);
    rail.name = `tslot_${z.toFixed(2)}`;
    rail.position.set(0, PLATE_TOP_Y + 0.00002, z);
    rail.receiveShadow = true;
    base.add(rail);
  }

  // Four brass corner hold-down caps
  for (const sx of [-0.23, 0.23]) {
    for (const sz of [-0.16, 0.16]) {
      const bolt = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.006, 6), brassMat);
      bolt.name = 'corner_bolt';
      bolt.position.set(sx, PLATE_TOP_Y + 0.003, sz);
      bolt.castShadow = true;
      bolt.receiveShadow = true;
      base.add(bolt);
    }
  }

  // Subtle reference grid (excluded from exports)
  const grid = new THREE.GridHelper(0.48, 24, 0xd9a441, 0x4b5360);
  grid.name = 'bench_grid';
  grid.position.set(0, PLATE_TOP_Y + 0.0012, 0);
  grid.scale.set(1, 1, 0.34 / 0.48);
  grid.userData.hbExportSkip = true;
  if (Array.isArray(grid.material)) {
    for (const m of grid.material) { m.opacity = 0.28; m.transparent = true; }
  } else if (grid.material) {
    grid.material.opacity = 0.28;
    grid.material.transparent = true;
  }
  base.add(grid);

  return base;
}

function buildPitchCircleRing(THREE, radius, colorHex = 0xd9a441) {
  const segs = 72;
  const pts = [];
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * radius, 0.022, Math.sin(a) * radius));
  }
  const geo = new THREE.BufferGeometry().setFromPoints(pts);
  const mat = new THREE.LineBasicMaterial({ color: colorHex, transparent: true, opacity: 0.78 });
  const line = new THREE.Line(geo, mat);
  line.name = 'pitch_circle_overlay';
  line.userData.hbExportSkip = true;
  return line;
}

function buildStandaloneMandrel(THREE, { shaftRadius, collarHeight }) {
  const grp = new THREE.Group();
  grp.name = 'gear_mandrel_assembly';
  const chromeMat = new THREE.MeshStandardMaterial({
    name: 'hardened_chrome',
    color: 0xd0d4da,
    roughness: 0.22,
    metalness: 0.92,
  });
  const bronzeMat = new THREE.MeshStandardMaterial({
    name: 'phosphor_bronze',
    color: 0xb27b44,
    roughness: 0.36,
    metalness: 0.84,
  });
  function turned(name, bottomRadius, topRadius, base, top, material, segments = 48) {
    const mesh = new THREE.Mesh(
      new THREE.CylinderGeometry(topRadius, bottomRadius, top - base, segments),
      material,
    );
    mesh.name = name;
    mesh.position.y = (base + top) / 2;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    grp.add(mesh);
  }
  // One continuous support from the plate to the underside of the hub.
  // The final bronze face sits 6.5 mm above the plate on both k003 inserts.
  const rim = shaftRadius + 0.0075;
  turned('mandrel_foot', rim, rim, 0, 0.003, chromeMat);
  turned('collar_chamfer', rim, rim - 0.0015, 0.003, 0.0045, bronzeMat);
  turned('thrust_collar', rim - 0.0015, rim - 0.0015, 0.0045, collarHeight, bronzeMat);
  turned('mandrel_pin', shaftRadius, shaftRadius, collarHeight, 0.037, chromeMat);
  turned('retaining_washer', shaftRadius + 0.003, shaftRadius + 0.003, 0.037, 0.039, bronzeMat);
  turned('cap', shaftRadius * 0.77, shaftRadius * 0.77, 0.039, 0.0415, chromeMat, 6);
  turned('cap_chamfer', shaftRadius * 0.77, shaftRadius * 0.64, 0.0415, 0.042, chromeMat, 6);
  return grp;
}

export function createGearPlayground({ container }) {
  let mounted = false;
  let mounting = false;
  let THREE = null;
  let gltfLoader = null;
  let viewerHandle = null;
  let rootGroup = null;
  let baseplateGroup = null;
  let gearsGroup = null;
  let ringsGroup = null;
  let selectionRing = null;
  let nudgeTimer = null;

  const gltfCache = new Map(); // sourceId -> THREE.Group
  const nodes = [];            // { id, parentId, spec, x, z, angleDeg, initialAngle, speedRatio, group, rotor }
  let nextSeq = 1;
  let selectedId = null;
  let snapAngleDeg = 0;
  let playing = true;
  let rootRpm = 24;
  let elapsedSec = 0;
  let showPitchCircles = true;
  let includeBaseplate = true;

  // UI refs
  let stageEl = null;
  let statusEl = null;
  let playBtnEl = null;
  let rpmRangeEl = null;
  let rpmValEl = null;
  let ratioValEl = null;
  let rpmReadoutEl = null;
  let teethReadoutEl = null;
  let chainReadoutEl = null;
  let trainChipsEl = null;
  let selectedInfoEl = null;
  let angleBtns = [];

  function setStatus(msg) {
    if (statusEl) statusEl.textContent = msg;
  }

  function requestOnceRedraw() {
    if (!viewerHandle) return;
    if (playing) {
      viewerHandle.requestFrames(true);
      return;
    }
    viewerHandle.requestFrames(true);
    if (nudgeTimer) clearTimeout(nudgeTimer);
    nudgeTimer = setTimeout(() => {
      nudgeTimer = null;
      if (!playing) viewerHandle?.requestFrames(false);
    }, 90);
  }

  function applyAngles(tSec) {
    for (const node of nodes) {
      if (!node.rotor) continue;
      node.rotor.rotation.y = gearAngleAtTime(node, rootRpm, tSec);
    }
  }

  function rebuildSelectionRing() {
    if (!THREE || !ringsGroup) return;
    if (selectionRing) {
      ringsGroup.remove(selectionRing);
      selectionRing.geometry?.dispose?.();
      selectionRing.material?.dispose?.();
      selectionRing = null;
    }
    const sel = nodes.find((n) => n.id === selectedId);
    if (!sel) return;
    const r = pitchRadius(sel.spec) + 0.0055;
    selectionRing = buildPitchCircleRing(THREE, r, 0x34d399);
    selectionRing.position.set(sel.x, 0.006, sel.z);
    ringsGroup.add(selectionRing);
  }

  function rebuildPitchRings() {
    if (!THREE || !ringsGroup) return;
    while (ringsGroup.children.length > 0) {
      const ch = ringsGroup.children[0];
      ringsGroup.remove(ch);
      ch.geometry?.dispose?.();
      ch.material?.dispose?.();
    }
    selectionRing = null;
    if (showPitchCircles) {
      for (const node of nodes) {
        const ring = buildPitchCircleRing(THREE, pitchRadius(node.spec), 0xd9a441);
        ring.position.set(node.x, 0, node.z);
        ringsGroup.add(ring);
      }
    }
    rebuildSelectionRing();
  }

  function syncTelemetryUI() {
    const summary = summarizeGearTrain(nodes, rootRpm);
    if (ratioValEl) ratioValEl.textContent = summary.ratioText;
    if (rpmReadoutEl) {
      rpmReadoutEl.textContent = nodes.length > 0
        ? `${summary.inputRpm.toFixed(1)} → ${summary.outputRpm.toFixed(1)} RPM`
        : '0.0 RPM';
    }
    if (teethReadoutEl) {
      teethReadoutEl.textContent = `${summary.totalTeeth}T (${summary.gearCount} gear${summary.gearCount === 1 ? '' : 's'})`;
    }
    if (chainReadoutEl) {
      const comparing = nodes.some((n) => n.comparison);
      chainReadoutEl.textContent = comparing ? 'Ratio study · ' + summary.chainText : summary.chainText;
    }

    const sel = nodes.find((n) => n.id === selectedId);
    if (selectedInfoEl) {
      if (!sel) {
        selectedInfoEl.textContent = 'Empty bench — click any gear to spawn the root drive gear.';
      } else {
        const rpmHere = rootRpm * sel.speedRatio;
        const dir = rpmHere >= 0 ? 'CCW' : 'CW';
        const rpMm = (pitchRadius(sel.spec) * 1000).toFixed(1);
        selectedInfoEl.textContent = `Selected parent: ${sel.spec.shortLabel} (${sel.spec.teeth}T, r_pitch ${rpMm}mm, ${Math.abs(rpmHere).toFixed(1)} RPM ${dir})`;
      }
    }

    if (trainChipsEl) {
      if (nodes.length === 0) {
        trainChipsEl.replaceChildren(el('span', 'gp-muted', 'No gears placed yet.'));
      } else {
        trainChipsEl.replaceChildren(...nodes.map((node, i) => {
          const btn = el('button', node.id === selectedId ? 'gp-chip active' : 'gp-chip');
          btn.type = 'button';
          const rpmHere = rootRpm * node.speedRatio;
          btn.textContent = `#${i + 1} ${node.spec.teeth}T (${rpmHere >= 0 ? '+' : ''}${rpmHere.toFixed(1)} RPM)`;
          btn.addEventListener('click', () => selectGear(node.id));
          return btn;
        }));
      }
    }
  }

  function selectGear(id) {
    selectedId = id;
    rebuildSelectionRing();
    syncTelemetryUI();
    requestOnceRedraw();
  }

  async function loadSourceScene(sourceId) {
    if (gltfCache.has(sourceId)) return gltfCache.get(sourceId);
    const isLocal = location.hostname === 'localhost' || location.hostname === '127.0.0.1';
    const primary = isLocal ? `./parts/${sourceId}/part.gltf` : `./parts/${sourceId}/part.glb`;
    const fallback = isLocal ? `./parts/${sourceId}/part.glb` : `./parts/${sourceId}/part.gltf`;

    const loadUrl = (url) => new Promise((resolve, reject) => {
      gltfLoader.load(url, (gltf) => resolve(gltf), undefined, reject);
    });

    let gltf;
    try {
      gltf = await loadUrl(primary);
    } catch {
      gltf = await loadUrl(fallback);
    }

    const sceneRoot = gltf.scene || gltf.scenes?.[0];
    sceneRoot.traverse((obj) => {
      if (obj.isMesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
      }
    });
    gltfCache.set(sourceId, sceneRoot);
    return sceneRoot;
  }

  async function buildGearInstance(spec, instanceId) {
    const src = await loadSourceScene(spec.sourceId);
    const root = new THREE.Group();
    root.name = `gear_${spec.id}_${instanceId}`;

    const rotor = new THREE.Group();
    rotor.name = `rotor_${spec.id}_${instanceId}`;

    if (spec.extractNode) {
      const target = src.getObjectByName(spec.extractNode);
      if (!target) throw new Error('Missing rotor ' + spec.extractNode);
      const cloned = target.clone(true);
      const [ox, oy, oz] = spec.recenterOffset;
      cloned.position.set(cloned.position.x + ox, cloned.position.y + oy, cloned.position.z + oz);
      rotor.add(cloned);
      const mandrel = buildStandaloneMandrel(THREE, spec);
      root.add(mandrel, rotor);
    } else {
      const cloned = src.clone(true);
      const rotSet = new Set(spec.rotatingNodes || []);
      const toMove = [];
      cloned.traverse((obj) => {
        if (rotSet.has(obj.name)) toMove.push(obj);
      });
      if (toMove.length !== rotSet.size) throw new Error('Incomplete rotor for ' + spec.id);
      for (const obj of toMove) {
        obj.parent?.remove(obj);
        rotor.add(obj);
      }
      root.add(cloned, rotor);
    }

    root.traverse((obj) => {
      obj.userData.hbPick = instanceId;
    });
    return { root, rotor };
  }

  async function addGear(gearId, opts = {}) {
    const spec = getGearSpec(gearId);
    if (!spec || !mounted) return null;
    setStatus(`Loading ${spec.title}…`);

    const instanceId = `gear-${nextSeq++}`;
    let built;
    try {
      built = await buildGearInstance(spec, instanceId);
    } catch {
      setStatus(`Could not load ${spec.title}.`);
      return null;
    }

    let node;
    const parent = opts.parentId !== undefined
      ? nodes.find((n) => n.id === opts.parentId)
      : nodes.find((n) => n.id === selectedId) || nodes[nodes.length - 1] || null;

    if (!parent) {
      const rx = Number.isFinite(opts.x) ? opts.x : 0;
      const rz = Number.isFinite(opts.z) ? opts.z : 0;
      node = {
        id: instanceId,
        parentId: null,
        spec,
        x: rx,
        z: rz,
        angleDeg: 0,
        initialAngle: 0,
        speedRatio: 1,
        group: built.root,
        rotor: built.rotor,
      };
    } else {
      const preferred = Number.isFinite(opts.angleDeg) ? opts.angleDeg : snapAngleDeg;
      const candidateAngles = [
        preferred,
        ...SNAP_ANGLES_DEG.filter((a) => a !== ((preferred % 360) + 360) % 360),
      ];
      let chosen = null;
      const childR = tipRadius(spec);
      for (const ang of candidateAngles) {
        const placed = computeMeshedPlacement(parent, spec, ang);
        if (!hasGearCollision(placed.x, placed.z, childR, nodes, parent.id)) {
          chosen = placed;
          break;
        }
      }
      if (!chosen) {
        setStatus(`No clearance around ${parent.spec.shortLabel} — select another gear or change angle.`);
        return null;
      }
      node = {
        id: instanceId,
        parentId: parent.id,
        spec,
        x: chosen.x,
        z: chosen.z,
        angleDeg: chosen.angleDeg,
        initialAngle: chosen.initialAngle,
        speedRatio: chosen.speedRatio,
        mirrorZ: chosen.mirrorZ,
        comparison: chosen.comparison,
        group: built.root,
        rotor: built.rotor,
      };
    }

    // Mirror matched helices in the rotor frame. Their shafts stay vertical.
    if (node.mirrorZ) node.rotor.scale.z = -1;
    node.group.position.set(node.x, 0, node.z);
    gearsGroup.add(node.group);
    nodes.push(node);
    applyAngles(elapsedSec);

    if (opts.select !== false) {
      selectedId = node.id;
    }
    rebuildPitchRings();
    syncTelemetryUI();
    requestOnceRedraw();

    if (parent) {
      const dMm = (Math.hypot(parent.x - node.x, parent.z - node.z) * 1000).toFixed(1);
      if (node.comparison) {
        setStatus(`Comparing ${spec.shortLabel} with ${parent.spec.shortLabel}. Different helix angles run side by side with a 2 mm gap.`);
        return node;
      }
      setStatus(`Meshed ${spec.shortLabel} (${spec.teeth}T) to ${parent.spec.shortLabel} at ${node.angleDeg}° (center distance ${dMm}mm).`);
    } else {
      setStatus(`Placed drive gear ${spec.shortLabel} (${spec.teeth}T) at workbench center.`);
    }
    return node;
  }

  function removeSelected() {
    if (!selectedId) return;
    // Remove selected gear and any downstream descendants
    const toRemove = new Set([selectedId]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const n of nodes) {
        if (n.parentId && toRemove.has(n.parentId) && !toRemove.has(n.id)) {
          toRemove.add(n.id);
          grew = true;
        }
      }
    }
    for (let i = nodes.length - 1; i >= 0; i--) {
      if (toRemove.has(nodes[i].id)) {
        const [rem] = nodes.splice(i, 1);
        gearsGroup?.remove(rem.group);
      }
    }
    selectedId = nodes.length > 0 ? nodes[nodes.length - 1].id : null;
    rebuildPitchRings();
    syncTelemetryUI();
    requestOnceRedraw();
    setStatus(`Removed ${toRemove.size} gear${toRemove.size === 1 ? '' : 's'}.`);
  }

  function clearAll() {
    while (nodes.length > 0) {
      const rem = nodes.pop();
      gearsGroup?.remove(rem.group);
    }
    selectedId = null;
    elapsedSec = 0;
    rebuildPitchRings();
    syncTelemetryUI();
    requestOnceRedraw();
    setStatus('Cleared workbench — pick any gear to spawn a drive gear.');
  }

  async function loadStarterTrain() {
    clearAll();
    setStatus('Loading 3-gear meshed starter train (12T → 24T → 32T)…');
    const created = [];
    for (let i = 0; i < STARTER_TRAIN.length; i++) {
      const step = STARTER_TRAIN[i];
      const parentId = step.parentIndex >= 0 ? created[step.parentIndex]?.id : null;
      const g = await addGear(step.gearId, {
        parentId,
        angleDeg: step.angleDeg,
        x: i === 0 ? -0.095 : undefined,
        z: i === 0 ? 0 : undefined,
        select: i === STARTER_TRAIN.length - 1,
      });
      if (!g) return;
      created.push(g);
    }
    setStatus('3-Gear Starter Train active (12T → 24T → 32T, 1 : 2.67) — click any gear to branch or snap more stages.');
  }

  function setPlaying(nextPlaying) {
    playing = Boolean(nextPlaying);
    if (playBtnEl) {
      playBtnEl.textContent = playing ? 'Pause Train' : 'Play Train';
      playBtnEl.setAttribute('aria-pressed', String(playing));
    }
    if (viewerHandle) {
      viewerHandle.requestFrames(playing);
    }
  }

  async function runExport(format) {
    if (!rootGroup) return;
    if (nodes.length === 0 && !includeBaseplate) {
      setStatus('Place at least one gear (or include the baseplate) before exporting.');
      return;
    }

    const prevBaseVis = baseplateGroup ? baseplateGroup.visible : true;
    const prevRingsVis = ringsGroup ? ringsGroup.visible : true;
    if (baseplateGroup) baseplateGroup.visible = includeBaseplate;
    if (ringsGroup) ringsGroup.visible = false;

    try {
      setStatus(`Building .${format} export…`);
      await new Promise((r) => setTimeout(r, 20));
      let bytes;
      let mime;
      if (format === 'glb') {
        const exporter = new GLTFExporter();
        const buf = await exporter.parseAsync(rootGroup, { binary: true });
        bytes = new Uint8Array(buf);
        mime = 'model/gltf-binary';
      } else if (format === 'usdz') {
        const exporter = new USDZExporter();
        bytes = await exporter.parseAsync(rootGroup);
        mime = 'model/vnd.usdz+zip';
      } else {
        const exporter = new STLExporter();
        const dv = exporter.parse(rootGroup, { binary: true });
        bytes = new Uint8Array(dv.buffer, dv.byteOffset, dv.byteLength);
        mime = 'model/stl';
      }
      const filename = `gear-train.${format}`;
      triggerBinaryDownload(bytes, filename, mime);
      setStatus(`Exported ${filename} (${fmtBytes(bytes.byteLength)}, ${nodes.length} gear${nodes.length === 1 ? '' : 's'}).`);
    } catch (err) {
      setStatus(`Export failed: ${err?.message || 'unknown error'}`);
    } finally {
      if (baseplateGroup) baseplateGroup.visible = prevBaseVis;
      if (ringsGroup) ringsGroup.visible = prevRingsVis;
      requestOnceRedraw();
    }
  }

  function buildUI() {
    container.replaceChildren();
    const shell = el('div', 'gp-shell');

    // Top telemetry + preset + export bar
    const bar = el('div', 'gp-toolbar');
    const leftGrp = el('div', 'gp-tool-group');

    playBtnEl = el('button', 'btn gp-btn-primary', 'Pause Train');
    playBtnEl.type = 'button';
    playBtnEl.id = 'gp-play-btn';
    playBtnEl.setAttribute('aria-pressed', 'true');
    playBtnEl.addEventListener('click', () => setPlaying(!playing));

    const starterBtn = el('button', 'btn', 'Load 3-Gear Starter Train');
    starterBtn.type = 'button';
    starterBtn.id = 'gp-starter-btn';
    starterBtn.addEventListener('click', () => void loadStarterTrain());

    const clearBtn = el('button', 'btn', 'Clear Bench');
    clearBtn.type = 'button';
    clearBtn.id = 'gp-clear-btn';
    clearBtn.addEventListener('click', clearAll);

    const baseCheckLbl = el('label', 'gp-check');
    const baseCheck = el('input');
    baseCheck.type = 'checkbox';
    baseCheck.checked = includeBaseplate;
    baseCheck.id = 'gp-include-base';
    baseCheck.addEventListener('change', () => { includeBaseplate = baseCheck.checked; });
    baseCheckLbl.append(baseCheck, el('span', '', 'Include baseplate'));

    leftGrp.append(playBtnEl, starterBtn, clearBtn, baseCheckLbl);

    const exportGrp = el('div', 'gp-tool-group');
    const expGlb = el('button', 'btn gp-btn-primary', 'Export .GLB ↓');
    expGlb.type = 'button';
    expGlb.id = 'gp-export-glb';
    expGlb.addEventListener('click', () => void runExport('glb'));

    const expUsdz = el('button', 'btn', 'Export .USDZ ↓');
    expUsdz.type = 'button';
    expUsdz.id = 'gp-export-usdz';
    expUsdz.addEventListener('click', () => void runExport('usdz'));

    const expStl = el('button', 'btn', 'Export .STL ↓');
    expStl.type = 'button';
    expStl.id = 'gp-export-stl';
    expStl.addEventListener('click', () => void runExport('stl'));

    exportGrp.append(expGlb, expUsdz, expStl);
    bar.append(leftGrp, exportGrp);

    // Live telemetry readout strip
    const telemetry = el('div', 'gp-telemetry');
    const mkStat = (label, initial, id) => {
      const box = el('div', 'gp-stat');
      const k = el('div', 'gp-stat-k', label);
      const v = el('div', 'gp-stat-v', initial);
      if (id) v.id = id;
      box.append(k, v);
      return { box, v };
    };
    const sRatio = mkStat('Overall Gear Ratio', '1 : 2.67', 'gp-ratio');
    const sRpm = mkStat('Input → Output RPM', '24.0 → 9.0 RPM', 'gp-rpm-readout');
    const sTeeth = mkStat('Total Teeth', '0T', 'gp-teeth');
    const sChain = mkStat('Meshed Chain', '—', 'gp-chain');
    ratioValEl = sRatio.v;
    rpmReadoutEl = sRpm.v;
    teethReadoutEl = sTeeth.v;
    chainReadoutEl = sChain.v;
    telemetry.append(sRatio.box, sRpm.box, sTeeth.box, sChain.box);

    // Main workspace: palette | 3D stage | controls
    const workspace = el('div', 'gp-workspace');

    // Left palette of real museum gears
    const palette = el('aside', 'gp-palette');
    palette.setAttribute('aria-label', 'Museum gear palette');
    const palHead = el('div', 'gp-panel-head');
    palHead.append(el('strong', '', 'Museum Gears (M4)'), el('span', 'gp-muted', 'Snap to selected'));
    const palList = el('div', 'gp-palette-list');

    for (const spec of GEAR_SPECS) {
      const card = el('div', 'gp-gear-card');
      const img = el('img', 'gp-gear-thumb');
      img.src = spec.thumb;
      img.alt = spec.title;
      img.loading = 'lazy';
      img.width = 56;
      img.height = 42;

      const info = el('div', 'gp-gear-info');
      const rpMm = (pitchRadius(spec) * 1000).toFixed(1);
      info.append(
        el('div', 'gp-gear-meta', `${spec.teeth}T · m=${spec.moduleMm}mm · r=${rpMm}mm`),
        el('div', 'gp-gear-title', spec.shortLabel),
      );

      const addBtn = el('button', 'btn gp-mini-btn', '+ Snap');
      addBtn.type = 'button';
      addBtn.dataset.spawnGear = spec.id;
      addBtn.addEventListener('click', () => void addGear(spec.id));

      card.append(img, info, addBtn);
      palList.append(card);
    }
    palette.append(palHead, palList);

    // Center 3D stage
    const stageWrap = el('div', 'gp-stage-wrap');
    stageEl = el('div', 'gp-stage');
    stageEl.id = 'gear-playground-stage';
    statusEl = el('div', 'gp-status', 'Opening 3D gear workbench…');
    statusEl.setAttribute('role', 'status');
    const hint = el('div', 'gp-hint', 'Drag to orbit · Scroll/pinch to zoom · Click any gear to select it as parent · Gold rings show reference pitch circles');
    stageWrap.append(stageEl, statusEl, hint);

    // Right kinematic & meshing inspector
    const inspector = el('aside', 'gp-inspector');
    inspector.setAttribute('aria-label', 'Meshing & drive controls');
    inspector.append(el('div', 'gp-panel-head', 'Drive & Meshing Controls'));

    selectedInfoEl = el('p', 'gp-sel-info', 'Loading starter train…');

    // RPM slider
    const rpmCtrl = el('div', 'gp-ctrl');
    const rpmLbl = el('div', 'gp-ctrl-lbl');
    rpmValEl = el('span', 'gp-mono', `${rootRpm} RPM`);
    rpmLbl.append(el('span', '', 'Drive Gear Speed'), rpmValEl);
    rpmRangeEl = el('input');
    rpmRangeEl.type = 'range';
    rpmRangeEl.id = 'gp-rpm-slider';
    rpmRangeEl.min = '-60';
    rpmRangeEl.max = '60';
    rpmRangeEl.step = '2';
    rpmRangeEl.value = String(rootRpm);
    rpmRangeEl.addEventListener('input', () => {
      rootRpm = Number(rpmRangeEl.value);
      rpmValEl.textContent = `${rootRpm} RPM`;
      syncTelemetryUI();
      requestOnceRedraw();
    });
    rpmCtrl.append(rpmLbl, rpmRangeEl);

    // Snap angle selector (0°, 45°, 90°, 135°, 180°, 225°, 270°, 315°)
    const angleCtrl = el('div', 'gp-ctrl');
    angleCtrl.append(el('div', 'gp-ctrl-lbl', 'Snap Angle Around Parent'));
    const angleGrid = el('div', 'gp-angle-grid');
    angleBtns = SNAP_ANGLES_DEG.map((deg) => {
      const b = el('button', deg === snapAngleDeg ? 'btn gp-mini-btn active' : 'btn gp-mini-btn', `${deg}°`);
      b.type = 'button';
      b.dataset.snapAngle = String(deg);
      b.addEventListener('click', () => {
        snapAngleDeg = deg;
        for (const other of angleBtns) {
          other.classList.toggle('active', Number(other.dataset.snapAngle) === deg);
        }
      });
      angleGrid.append(b);
      return b;
    });
    angleCtrl.append(angleGrid);

    // Pitch circle overlay toggle
    const pitchLbl = el('label', 'gp-check');
    const pitchCheck = el('input');
    pitchCheck.type = 'checkbox';
    pitchCheck.checked = showPitchCircles;
    pitchCheck.addEventListener('change', () => {
      showPitchCircles = pitchCheck.checked;
      rebuildPitchRings();
      requestOnceRedraw();
    });
    pitchLbl.append(pitchCheck, el('span', '', 'Show reference pitch circles'));

    // Remove selected gear button
    const removeBtn = el('button', 'btn gp-danger', 'Remove Selected Gear');
    removeBtn.type = 'button';
    removeBtn.id = 'gp-remove-btn';
    removeBtn.addEventListener('click', removeSelected);

    const trainHead = el('div', 'gp-panel-head gp-placed-head', 'Active Gear Train');
    trainChipsEl = el('div', 'gp-placed-list');

    inspector.append(
      selectedInfoEl,
      rpmCtrl,
      angleCtrl,
      pitchLbl,
      removeBtn,
      trainHead,
      trainChipsEl,
    );

    workspace.append(palette, stageWrap, inspector);
    shell.append(bar, telemetry, workspace);
    container.append(shell);
  }

  async function ensureMounted() {
    if (mounted || mounting) return;
    mounting = true;
    buildUI();
    try {
      const [viewerMod, loaderMod] = await Promise.all([
        import(VIEWER_URL),
        import(GLTF_LOADER_URL),
      ]);
      gltfLoader = new loaderMod.GLTFLoader();
      gltfLoader.setCrossOrigin('anonymous');

      const stageCatalog = {
        version: 1,
        project: { slug: 'gear-museum', title: 'Gear Train Playground' },
        pieces: [{ item_id: '__bench__', title: 'Workbench', size_m: [0.46, 0.08, 0.34], files: {} }],
      };

      viewerHandle = await viewerMod.mount(stageEl, {
        catalog: stageCatalog,
        mode: 'scene',
        look: 'studio',
        ground: { kind: 'studio' },
        placeholder: 'none',
        labels: false,
        animControl: false,
        camera: { azimuth: 12, elevation: 42, distance: 0.44, target: [0.01, 0.02, 0], fov: 38 },
        extras: (three) => {
          THREE = three;
          rootGroup = new THREE.Group();
          rootGroup.name = 'gear_train_root';
          baseplateGroup = buildWorkbenchBaseplate(THREE);
          gearsGroup = new THREE.Group();
          gearsGroup.name = 'meshed_gears';
          gearsGroup.position.y = PLATE_TOP_Y;
          ringsGroup = new THREE.Group();
          ringsGroup.name = 'pitch_circle_overlays';
          ringsGroup.position.y = PLATE_TOP_Y;
          ringsGroup.userData.hbExportSkip = true;
          rootGroup.add(baseplateGroup, gearsGroup, ringsGroup);
          return {
            object: rootGroup,
            onFrame: (dt) => {
              if (playing && nodes.length > 0) {
                elapsedSec += Math.min(0.1, Math.max(0, dt || 0));
                applyAngles(elapsedSec);
              }
            },
            pick: true,
          };
        },
        onPick: (info) => {
          if (info?.extra && typeof info.extra === 'string' && info.extra.startsWith('gear-')) {
            selectGear(info.extra);
          }
        },
      });

      mounted = true;
      setPlaying(true);
      await loadStarterTrain();
    } catch (err) {
      setStatus(`Gear Playground could not initialize 3D view: ${err?.message || 'WebGL unavailable'}`);
    } finally {
      mounting = false;
    }
  }

  return {
    open: ensureMounted,
    addGear,
    loadStarterTrain,
    clearAll,
    setPlaying,
    exportFormat: runExport,
    getState: () => ({
      mounted,
      playing,
      rootRpm,
      elapsedSec,
      count: nodes.length,
      selectedId,
      summary: summarizeGearTrain(nodes, rootRpm),
      gears: nodes.map((n) => ({
        id: n.id,
        gearId: n.spec.id,
        teeth: n.spec.teeth,
        x: n.x,
        z: n.z,
        speedRatio: n.speedRatio,
        rotY: n.rotor?.rotation?.y || 0,
      })),
    }),
  };
}
