# Gear Museum

A kinetic gallery of gear trains, built one machine at a time. Every exhibit runs on
an ideal two-layer peg board. The checker proves the gears fit, their contacts
transmit motion, and the output meets the plinth's exact speed and direction.

## Visit the museum

Open the static site to see the whole collection. Select a machine to inspect its
gears, axles, meshes and output ratio. Pause or reset motion, or isolate a layer
when two gears share a peg. A fragment such as `#a002` opens a specific plinth. Open its gear register to compare signed speeds wheel by wheel. The open-plinth catalogue shows the brief, preview, tier and estimated effort for each commission.

For a local preview, generate the machine index and serve the repository:

```sh
npm run registry
npm run serve
```

Open `http://localhost:8080/`. Run `npm run registry -- --without-history` when
previewing an unpacked folder. Reserved museum exhibits use the museum's credit when no
commit history is available. GitHub Pages builds the index from full history and
publishes on pushes to the default branch.

## Add a machine

1. Find an open plinth at [Help build Gear Museum](https://loopfunder.com/help-build/gear-museum).
2. Read the [machine format](docs/FORMAT.md), the [quality standard](docs/QUALITY.md) and your item’s `spec` in `desk/items/`.
3. Put your machine in the exact slot, such as `machines/a004.json`.
4. Run `node tools/desk-check/local.mjs machines/a004.json` and look for `ACCEPTED`.
5. Open a pull request titled with the item ID and adding only that file. Put
   the public `lease_ref`, or a blank, on the Lease line.

See `CONTRIBUTING.md` for the desk workflow and `SECURITY.md` for private reporting.
Code and documentation use Apache 2.0 (`LICENSE`). Contributions in `machines/`
use CC BY 4.0 (`LICENSE-MACHINES`); the index carries the author credit.

## Checks and publishing

Run `npm test` with Node 22. No dependencies need installing. The workflow runs
the gate and verifier from the base commit. The pull request supplies a single
regular UTF-8 JSON file, capped at 4,096 bytes. The base branch supplies both the
acceptance spec and the collection used for copy detection. The final step
requires an accepted verdict. Only the desk's App can open a removal.

To regenerate the 30 commissions, three founding records and three current teaching seed records, run
`node tools/desk-check/make-items.mjs`. The museum site needs a static host and its
generated index and thumbnails. The same registry command builds both. The Pages workflow assembles and publishes those assets.

For the repository owner, set Pages source to GitHub Actions, keep default
workflow permissions read-only, and require the `desk-check` status on the
default branch. Require an up-to-date branch before merging, including merges
made by the desk App, so the verdict covers the current collection. Block
force pushes and branch deletion. Give the desk's App the
branch-creation bypass required for its `desk/` branches. The deploy job skips
private repositories.

## Live floor and replay

Select a plinth on the gallery floor to inspect its commission or open the machine on the observation bench. The commission card shows the tier and estimated minutes. Its claim link opens that specific plinth on the project board.

While the page is visible, the floor checks the published machine index and public desk activity every 15 seconds. The desk supplies the builder and status. The index supplies the drawing. During a desk outage the floor continues reading the index and retries activity with increasing delays. Visitor markers follow pointer and keyboard focus. Use **Visitor markers** to change visibility. Reduced motion starts with markers and autoplay off.

Open `?replay=1` on the museum URL for a direct replay. The slider steps through installations and removals. Undated machines use published order, and former installations use a labelled marker when their drawing is unavailable. **Return to live** restores the current gallery. The final frame uses the current published collection and live plinth states.

All viewer modules and the commissioning fallback ship under `src/` in the existing Pages layout. The fallback supplies titles, tiers and minutes during a withdrawal before the next index is available. If commissions change, update `src/plinths.json` alongside them and run `node --test test/museum-live.test.mjs`.

### Developer checks and recording

From the project root, with the generated `machines/index.json` and thumbnails present:

- `node --test test/museum-live.test.mjs` runs the state, timing, metadata and presence checks with the recorded public feed and staged transitions.
- `python -B tools/check-live-view.py` runs keyboard, pointer, replay, offline and presence interactions in headless Chromium at 375 and 1440 pixels. The harness serves the public asset tree under `/gear-museum/` and supplies local desk fixtures.
- `node tools/make-replay.mjs` records the actual viewer to [the replay](shots/replay.webm) and [the poster](shots/replay.jpg). The optional first argument selects a Python executable. Recording uses Python Playwright, an available headless Chromium, curl and ffmpeg. It reads the public activity and timeline once, renders the slider positions, and holds the first and final frames. The existing Pages assembly includes both files from `shots/`.

The static viewer has no package dependencies. Browser QA and capture are optional developer tools.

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
