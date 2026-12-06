# Quality Standard — Gear Museum

Every part in `parts/k001` through `parts/k030` must pass three deterministic verification gates before merging:

1. **Tier-1 Sandbox Gate (`tools/desk-check/sandbox-entry.mjs`)**:
   - Exact 3-file bundle (`build.py`, `part.gltf`, `part.json`), no symlinks or hidden files.
   - `build.py` passes `tools/desk-check/ast-check.py` (no forbidden imports, builtins, or file/script I/O).
   - `part.gltf` passes strict glTF 2.0 validation, JPEG SOF dimension bounds, SHA-256 texture manifest verification, grounding (`|min_y| <= 0.015 m`), bounding limits, and triangle budgets.
2. **Tier-2 / Tier-3 Deterministic Rebuild (`tools/desk-check/rebuild-compare.py`)**:
   - Re-executes `build.py` in isolated headless Blender 5.3.0 (`--factory-startup --disable-autoexec --offline-mode`).
   - Verifies exact vertex/triangle count parity, bounding box delta (`<= 0.0005 m`), bidirectional Chamfer (`<= 0.001 m`) and Hausdorff (`<= 0.0025 m`) distances, normal/UV attribute parity, material & texture SHA-256 parity, and kinematic animation parity.
3. **Geometry & 4-View Cycles Lookdev (`tools/render_gauntlet.py`)**:
   - Enforces automated backface and floating-island geometry checks.
   - Renders a 2x2 Cycles AgX contact sheet (Hero 3/4, Opposite 3/4, Low Side Elevation, Macro Tooth/Material) and an 800x600 JPEG hero thumbnail.
