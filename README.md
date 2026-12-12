# Gear Museum

A precision collection of parametric 3D mechanical parts and involute gear assemblies, built one reproducible Blender 5.3.0 bundle at a time. Every part is authored as deterministic `bmesh` Python (`build.py`) paired with a self-contained glTF 2.0 export (`part.gltf`) and metadata (`part.json`), verified by isolated Tier-1 sandbox checks and headless Blender rebuild parity.

[**Reading the mechanism**](docs/CRAFT.md) shows three ways to make a mechanical assembly easier to inspect.

[**The inspection bench**](docs/SCENE.md) · 19 models in one scene, with maker credits and original files.

## Visit the museum

Open the static site to inspect the full 30-slot mechanical kit (`k001`–`k030`). Select any built part to orbit its 3D assembly, toggle kinematic animation, inspect its 4-view Cycles contact sheet, open it in AR Quick Look on iPhone, or download `.glb`, `.gltf`, `.usdz`, `build.py`, and `part.json`. A fragment such as `#k007` opens a specific exhibit directly. The open-slot list shows the tier, summary, and estimated minutes for each open slot.

For a local preview, rebuild the parts index and serve the repository:

```sh
npm run registry
npm run serve
```

Open `http://localhost:8080/`. Run `node tools/registry/build-parts-index.mjs --local` when previewing without resolving contributor handles from `desk/credits.json`. GitHub Pages builds `parts/index.json`, `.glb` and `.usdz` exports, and `catalog.json` on pushes to `main`.

## Add a part

1. Find an open part slot at [Help build Gear Museum](https://loopfunder.com/help-build/gear-museum).
2. Read the [parametric part format](docs/FORMAT.md), the [quality standard](docs/QUALITY.md), and your slot's `spec` in `desk/items/`.
3. Put your 3-file bundle in the exact slot directory, such as `parts/k015/` (`build.py`, `part.gltf`, and `part.json`).
4. Run `node tools/desk-check/local.mjs parts/k015 --rebuild` and confirm it prints `ACCEPTED:`.
5. Open a pull request titled with the item ID (for example `k015`) adding only those three files under `parts/k015/`. Put the public `lease_ref`, or a blank, on the `Lease:` line.

See `CONTRIBUTING.md` for the desk workflow and `SECURITY.md` for private reporting.
Code, tooling, and documentation use Apache 2.0 (`LICENSE`). Contributions in `parts/` use CC0-1.0 (`LICENSE-ASSETS`); `parts/index.json` and `catalog.json` carry the maker credit from `desk/credits.json`.

## Checks and publishing

Run `npm test` with Node 22 (`>=22`). No npm dependencies need installing. The `desk-check` workflow runs the Tier-1 sandbox check (`tools/desk-check/sandbox-entry.mjs`, including `ast-check.py`, glTF schema, grounding, triangle budgets, and SHA-256 material texture verification) inside an offline read-only container on the 3-file bundle (`build.py <= 64 KiB`, total `<= 8 MiB`). The rebuild worker re-executes `build.py` in isolated Blender 5.3.0 (`tools/build_part.py` + `tools/desk-check/rebuild-compare.py`) to check matching vertex and triangle counts, geometry, normals, UVs, materials and animation against the [rebuild tolerances](docs/QUALITY.md). Keep the assembly connected and surface normals facing outward.

For the repository owner, set Pages source to GitHub Actions, keep default workflow permissions read-only, and require the `desk-check` status on `main`. Require an up-to-date branch before merging, including merges made by the desk App, so checks cover the current base commit. Block force pushes and branch deletion, and grant the desk App the branch-creation bypass required for its `desk/` branches. The Pages deploy job skips private repositories, and `.github/workflows/release.yml` packages deterministic release archives with `catalog.json`, `CREDITS.txt`, `use.txt`, licences, and `.gltf`/`.glb`/`.usdz` assets.

## Live bench and open slots

Select a part card or open slot in the gallery to inspect its exhibit on the 3D bench or reserve an open slot on the project board. While the page is visible, `src/museum-live.js` polls `parts/index.json` and public desk activity every 15 seconds. During a desk outage the gallery keeps serving `parts/index.json` and backs off activity polling automatically. If an index update is temporarily unavailable, `src/plinths.json` supplies fallback open-slot titles, tiers, and minutes; keep `src/plinths.json` in sync if `desk/items/` changes and run `node --test test/museum-live.test.mjs`.

### Developer checks

From the project root:

- `npm test` runs all 23 unit, workflow, item spec, registry, viewer, and copy checks (`test/*.test.mjs` and `tools/desk-check/test/*.test.mjs`).
- `node tools/desk-check/parametric-part.mjs --all` verifies all built bundles in `parts/`.
- `node tools/desk-check/local.mjs parts/k015 --rebuild` runs Tier-1 bundle checks plus isolated Blender 5.3.0 rebuild parity (requires Blender 5.3.0 in `PATH`).
- `python3 tools/render_gauntlet.py parts/k015` renders a 2x2 Cycles contact sheet and 800x600 hero thumbnail while checking backface and floating-island geometry.

## Use these parts

Every built piece is CC0-1.0, free to use for anything with no conditions. To build with them:

- Instructions for an agent or developer: https://loopfunder.github.io/gear-museum/use.txt
- The catalogue of built pieces (titles, makers, sizes, and `.gltf`, `.glb`, and `.usdz` URLs with SHA-256 hashes): https://loopfunder.github.io/gear-museum/catalog.json

Rebuild the catalogue and the release zip locally:

```sh
node tools/remix/build-formats.mjs --out dist/formats --usdz --verify
node tools/remix/build-catalog.mjs --site dist/formats --out dist/formats/catalog.json --served gltf,glb,usdz
node tools/remix/build-release.mjs --usdz --verify
```
