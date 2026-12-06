# Parametric Part Format

Claim one slot (`k001` through `k030`) and submit a 3-file bundle under `parts/<id>/`:

- `build.py` — deterministic Blender 5.3.0 Python script defining `def build_part():` (`<= 64 KiB`).
- `part.gltf` — self-contained glTF 2.0 JSON with embedded base64 buffers and manifest-locked JPEG textures.
- `part.json` — metadata (`slot`, `title`, `note`, `licence: "CC0-1.0"`, `handle`, `attested_original: true`).

Run the local deterministic check before opening a pull request:

```sh
node tools/desk-check/local.mjs parts/k015
```

## Rules and Constraints

- **Coordinate system**: Blender `+Z` up during `build_part()`, exported as glTF `+Y` up in real-world metres, grounded at `Y = 0` (`Z = 0` in Blender) and centred near `(0, 0)`.
- **Bundle limits**: Maximum 3 files (`build.py`, `part.gltf`, `part.json`), total bundle size `<= 8 MiB` (`8,388,608` bytes), `build.py <= 64 KiB`.
- **Allowed imports in `build.py`**: `bpy`, `bmesh`, `mathutils`, `math`, `kit.lib.materials` (`load_material`, `apply_box_uv`, `VALID_MATERIALS`).
- **Materials**: Every mesh must use materials loaded via `load_material(name)` from `kit/materials/manifest.json` (`machined_steel`, `hardened_chrome`, `brushed_brass`, `phosphor_bronze`, `cast_iron_housing`, `anodized_aluminum_dark`, `anodized_aluminum_cobalt`, `oxide_black_steel`, `matte_nitrile_rubber`, `ceramic_bearing_white`).
- **Manifold & connected geometry**: Outward-facing normals (`recalc_face_normals`), zero floating islands (every sub-part physically seated against the grounded assembly), and `min_z = 0.0` at all animation frames.
- **Node naming**: Every glTF node name must begin with `<id>_` (for example `k015_ring_gear`).
- **Licence**: All assets under `parts/` are dedicated to the public domain under `CC0-1.0` (`LICENSE-ASSETS`).
