// Shared 3D viewer adapter for Gear Museum.
// Mounts https://loopfunder.com/js/hb-viewer/v1/hb-viewer.js at true world scale (metres)
// in studio workbench mode with glTF kinematic animation playback.

export const SHARED_VIEWER_URL = 'https://loopfunder.com/js/hb-viewer/v1/hb-viewer.js';
export const CATALOG_URL = 'https://loopfunder.com/catalog/gear-museum.json';

// Curated bench coordinates (x, y, yawDeg) from tools/render_world.py (Blender Z-up metres).
export const BENCH_LAYOUT = Object.freeze({
  k007: [-0.30, 0.16, 15.0],
  k003: [-0.08, 0.17, -8.0],
  k006: [0.14, 0.16, -25.0],
  k014: [0.33, 0.15, 18.0],

  k005: [-0.31, -0.01, 12.0],
  k009: [-0.13, 0.00, -18.0],
  k010: [0.07, -0.01, 10.0],
  k004: [0.25, -0.01, -14.0],
  k011: [0.39, -0.01, -30.0],

  k001: [-0.30, -0.18, 8.0],
  k002: [-0.16, -0.18, 24.0],
  k008: [-0.03, -0.18, 0.0],
  k012: [0.13, -0.18, 12.0],
  k013: [0.30, -0.18, -12.0],

  // The 320 mm display at k015 needs the full depth of the two rear rows.
  k015: [0.31, 0.43, 0],
  k017: [-0.325, 0.35, 0],
  k021: [-0.103, 0.357, 5],
  k026: [-0.30, 0.48, -7],
  k030: [-0.08, 0.52, 5],
});

export function pieceUrl(itemId) {
  const id = String(itemId || '').trim();
  return `https://loopfunder.com/help-build/gear-museum/piece/${encodeURIComponent(id)}`;
}

// True-scale placement in metres (+Y up, grounded at y = 0).
export function placeGear(piece, index = 0) {
  const id = String(piece?.item_id || piece?.id || '').trim();
  const entry = BENCH_LAYOUT[id];
  if (entry) {
    const [bx, by, yawDeg] = entry;
    // Convert Blender Z-up (x, y) to glTF/Three.js Y-up (x, 0, -y)
    return {
      position: [bx, 0, -by],
      rotationY: (yawDeg * Math.PI) / 180,
      scale: 1,
    };
  }

  // Keep unassigned exhibits behind the two curated rear rows.
  const numMatch = /^k(\d{3})$/.exec(id);
  const overflowIdx = numMatch ? Math.max(0, Number(numMatch[1]) - 15) : Math.max(0, index - 14);
  const cols = 5;
  const col = overflowIdx % cols;
  const row = Math.floor(overflowIdx / cols);
  const bx = -0.32 + col * 0.16;
  const by = 0.73 + row * 0.18;
  return {
    position: [bx, 0, -by],
    rotationY: 0,
    scale: 1,
  };
}

export function fallbackCatalogFromIndex(indexData) {
  const items = Array.isArray(indexData?.items) ? indexData.items : [];
  const pieces = items
    .filter((item) => item?.built === true)
    .map((item) => {
      const extent = item.geometry?.bounds?.extent;
      const sizeM = Array.isArray(extent) && extent.length >= 3
        ? [Number(extent[0]) || 0.12, Number(extent[1]) || 0.06, Number(extent[2]) || 0.12]
        : [0.12, 0.06, 0.12];
      return {
        item_id: item.id,
        title: item.part?.title ?? item.title ?? item.id,
        maker: item.builder ?? item.part?.handle ?? '~gear-kit-smith',
        piece_url: pieceUrl(item.id),
        thumbnail_url: `./thumbs/${item.id}.jpg`,
        files: {
          gltf: { url: `./parts/${item.id}/part.gltf` },
        },
        size_m: sizeM,
      };
    });

  return {
    version: 1,
    project: {
      slug: 'gear-museum',
      title: 'Gear Museum',
      piece_count: pieces.length,
    },
    pieces,
  };
}

let cachedMount = null;
async function defaultMountViewer(container, options) {
  if (!cachedMount) {
    const mod = await import(SHARED_VIEWER_URL);
    cachedMount = mod.mount;
  }
  return cachedMount(container, options);
}

export function createBenchViewer({ container, onPick, onAnimationState, mountViewer = defaultMountViewer }) {
  let handle = null;
  let builtIds = new Set();
  let pendingFocusId = null;
  let playing = false;
  let hasAnimations = false;
  let mountSeq = 0;

  return {
    async mountCatalog(indexData, liveCatalog = null) {
      const seq = ++mountSeq;
      const resolved = (liveCatalog && Array.isArray(liveCatalog.pieces) && liveCatalog.pieces.length > 0)
        ? liveCatalog
        : fallbackCatalogFromIndex(indexData);

      builtIds = new Set(resolved.pieces.map((p) => p.item_id || p.id).filter(Boolean));

      if (handle) {
        handle.dispose();
        handle = null;
      }

      const nextHandle = await mountViewer(container, {
        catalog: resolved,
        place: placeGear,
        mode: 'scene',
        look: 'studio',
        ground: { kind: 'studio' },
        camera: { azimuth: 8, elevation: 30, fov: 38 },
        // The shared studio viewer defaults to 18, fewer than this bench holds.
        maxLoaded: resolved.pieces.length,
        placeholder: 'none',
        animate: true,
        animControl: false,
        onAnimationState: (state) => {
          playing = Boolean(state?.playing);
          hasAnimations = Boolean(state?.hasAnimations);
          onAnimationState?.({ playing, hasAnimations });
        },
        onPick: (piece) => {
          const id = piece?.item_id || piece?.id;
          if (id) onPick?.(id);
        },
      });

      if (seq !== mountSeq) {
        nextHandle?.dispose?.();
        return;
      }
      handle = nextHandle;

      if (pendingFocusId && builtIds.has(pendingFocusId)) {
        const targetId = pendingFocusId;
        pendingFocusId = null;
        handle?.focus?.(targetId);
      }
    },

    focus(id) {
      if (!id) return;
      if (!handle) {
        pendingFocusId = id;
        return;
      }
      if (builtIds.has(id)) {
        handle.focus(id);
      }
    },

    play() {
      handle?.play?.();
    },

    pause() {
      handle?.pause?.();
    },

    toggleMotion() {
      if (playing) {
        handle?.pause?.();
      } else {
        handle?.play?.();
      }
      return playing;
    },

    isPlaying() {
      return playing;
    },

    hasAnimations() {
      return hasAnimations;
    },

    resetOverview() {
      pendingFocusId = null;
      // V1's keyboard reset restores the curated camera. frame() uses a generic angle.
      const root = container?.querySelector?.('.hbv-root');
      const Key = root?.ownerDocument?.defaultView?.KeyboardEvent;
      if (Key) {
        root.dispatchEvent(new Key('keydown', { key: 'Escape' }));
        const reset = new Key('keydown', { key: '0', cancelable: true });
        root.dispatchEvent(reset);
        if (reset.defaultPrevented) return;
      }
      handle?.frame?.();
    },

    isMounted() {
      return Boolean(handle);
    },

    dispose() {
      mountSeq += 1;
      if (handle) {
        handle.dispose();
        handle = null;
      }
    },
  };
}
