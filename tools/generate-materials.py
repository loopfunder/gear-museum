#!/usr/bin/env python3
"""
Deterministic procedural PBR texture generator for gear-museum.
Generates 10 cohesive precision mechanical PBR materials (512x512 seamless JPEGs:
albedo, packed metallic-roughness [R=AO, G=Roughness, B=Metallic], and OpenGL normal maps)
and writes kit/materials/manifest.json with exact SHA-256 hashes of all 30 texture files.
"""

import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MAT_DIR = ROOT / "kit" / "materials"
SIZE = 512


def tileable_noise(size: int, freq: int, seed: int) -> np.ndarray:
    """Smooth periodic value noise on [0, 1] with exact wrap-around tiling."""
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float64)
    y = np.linspace(0, freq, size, endpoint=False)
    x = np.linspace(0, freq, size, endpoint=False)
    yi = np.floor(y).astype(int)
    xi = np.floor(x).astype(int)
    yf = y - yi
    xf = x - xi
    u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
    v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)

    x0 = xi % freq
    x1 = (xi + 1) % freq
    y0 = yi % freq
    y1 = (yi + 1) % freq

    g00 = grid[np.ix_(y0, x0)]
    g10 = grid[np.ix_(y0, x1)]
    g01 = grid[np.ix_(y1, x0)]
    g11 = grid[np.ix_(y1, x1)]

    nx0 = g00 * (1.0 - u[None, :]) + g10 * u[None, :]
    nx1 = g01 * (1.0 - u[None, :]) + g11 * u[None, :]
    return nx0 * (1.0 - v[:, None]) + nx1 * v[:, None]


def fbm_tileable(size: int, base_freq: int, octaves: int, seed: int, persistence: float = 0.5) -> np.ndarray:
    total = np.zeros((size, size), dtype=np.float64)
    amp = 1.0
    norm = 0.0
    freq = base_freq
    for i in range(octaves):
        total += amp * tileable_noise(size, min(freq, size // 2), seed + i * 97)
        norm += amp
        amp *= persistence
        freq *= 2
    return total / norm


def anisotropic_fbm(size: int, fx: int, fy: int, octaves: int, seed: int) -> np.ndarray:
    """Tileable stretched noise for lathe-turned and brushed metallic finishes."""
    total = np.zeros((size, size), dtype=np.float64)
    amp = 1.0
    norm = 0.0
    for i in range(octaves):
        rng = np.random.default_rng(seed + i * 131)
        gx = max(2, min(fx * (2 ** i), size // 2))
        gy = max(2, min(fy * (2 ** i), size // 2))
        grid = rng.random((gy, gx), dtype=np.float64)
        y = np.linspace(0, gy, size, endpoint=False)
        x = np.linspace(0, gx, size, endpoint=False)
        yi = np.floor(y).astype(int)
        xi = np.floor(x).astype(int)
        yf = y - yi
        xf = x - xi
        u = xf * xf * (3 - 2 * xf)
        v = yf * yf * (3 - 2 * yf)
        g00 = grid[np.ix_(yi % gy, xi % gx)]
        g10 = grid[np.ix_(yi % gy, (xi + 1) % gx)]
        g01 = grid[np.ix_((yi + 1) % gy, xi % gx)]
        g11 = grid[np.ix_((yi + 1) % gy, (xi + 1) % gx)]
        nx0 = g00 * (1.0 - u[None, :]) + g10 * u[None, :]
        nx1 = g01 * (1.0 - u[None, :]) + g11 * u[None, :]
        total += amp * (nx0 * (1.0 - v[:, None]) + nx1 * v[:, None])
        norm += amp
        amp *= 0.55
    return total / norm


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """Compute tileable tangent-space OpenGL normal map (RGB uint8) from height [0..1]."""
    h = height.astype(np.float64)
    dx = (
        np.roll(np.roll(h, -1, axis=1), -1, axis=0)
        + 2.0 * np.roll(h, -1, axis=1)
        + np.roll(np.roll(h, -1, axis=1), 1, axis=0)
        - np.roll(np.roll(h, 1, axis=1), -1, axis=0)
        - 2.0 * np.roll(h, 1, axis=1)
        - np.roll(np.roll(h, 1, axis=1), 1, axis=0)
    ) * (strength * 0.25)
    dy = (
        np.roll(np.roll(h, -1, axis=0), -1, axis=1)
        + 2.0 * np.roll(h, -1, axis=0)
        + np.roll(np.roll(h, -1, axis=0), 1, axis=1)
        - np.roll(np.roll(h, 1, axis=0), -1, axis=1)
        - 2.0 * np.roll(h, 1, axis=0)
        - np.roll(np.roll(h, 1, axis=0), 1, axis=1)
    ) * (strength * 0.25)

    nx = -dx
    ny = dy
    nz = np.ones_like(h)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    rgb = np.stack([(nx * 0.5 + 0.5), (ny * 0.5 + 0.5), (nz * 0.5 + 0.5)], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def pack_mr(ao: np.ndarray, rough: np.ndarray, metal: np.ndarray) -> np.ndarray:
    """Pack glTF ORM texture: R=AO, G=Roughness, B=Metallic."""
    rgb = np.stack([np.clip(ao, 0.0, 1.0), np.clip(rough, 0.0, 1.0), np.clip(metal, 0.0, 1.0)], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def to_rgb_u8(arr: np.ndarray) -> np.ndarray:
    return np.clip(np.round(arr * 255.0), 0, 255).astype(np.uint8)


def lerp_color(t: np.ndarray, c0, c1) -> np.ndarray:
    t3 = np.clip(t, 0.0, 1.0)[..., None]
    return np.array(c0, dtype=np.float64) * (1.0 - t3) + np.array(c1, dtype=np.float64) * t3


# ---------------------------------------------------------------------------
# 10 Cohesive Precision Mechanical PBR Materials
# ---------------------------------------------------------------------------

def gen_machined_steel():
    grooves = anisotropic_fbm(SIZE, 3, 72, 4, seed=2101)
    fine = anisotropic_fbm(SIZE, 6, 144, 3, seed=2102)
    macro = fbm_tileable(SIZE, 5, 3, seed=2103)
    val = np.clip(0.56 + 0.14 * grooves + 0.06 * fine + 0.04 * (macro - 0.5), 0.44, 0.78)
    albedo = np.stack([val * 0.96, val * 0.98, val * 1.03], axis=-1)
    rough = np.clip(0.24 + 0.12 * (1.0 - grooves) + 0.05 * (1.0 - fine), 0.18, 0.40)
    metal = np.full((SIZE, SIZE), 0.94)
    height = 0.55 * grooves + 0.35 * fine + 0.10 * macro
    ao = np.full((SIZE, SIZE), 0.96)
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.5), {}


def gen_hardened_chrome():
    hone = anisotropic_fbm(SIZE, 2, 96, 3, seed=2201)
    micro = fbm_tileable(SIZE, 24, 3, seed=2202)
    val = np.clip(0.74 + 0.08 * hone + 0.04 * micro, 0.66, 0.88)
    albedo = np.stack([val * 0.97, val * 0.99, val * 1.02], axis=-1)
    rough = np.clip(0.11 + 0.08 * (1.0 - hone) + 0.03 * micro, 0.08, 0.22)
    metal = np.full((SIZE, SIZE), 0.98)
    height = 0.70 * hone + 0.30 * micro
    ao = np.full((SIZE, SIZE), 0.98)
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=0.8), {}


def gen_brushed_brass():
    brush = anisotropic_fbm(SIZE, 3, 80, 4, seed=2301)
    fine = anisotropic_fbm(SIZE, 6, 160, 3, seed=2302)
    patina = fbm_tileable(SIZE, 6, 4, seed=2303)
    t = np.clip(0.55 * brush + 0.25 * fine + 0.20 * patina, 0.0, 1.0)
    albedo = lerp_color(t, (0.64, 0.47, 0.18), (0.86, 0.69, 0.32))
    rough = np.clip(0.22 + 0.13 * (1.0 - brush) + 0.06 * (1.0 - patina), 0.18, 0.42)
    metal = np.full((SIZE, SIZE), 0.94)
    height = 0.55 * brush + 0.35 * fine + 0.10 * patina
    ao = 0.90 + 0.10 * brush
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.4), {}


def gen_phosphor_bronze():
    grain = anisotropic_fbm(SIZE, 4, 64, 4, seed=2401)
    mottle = fbm_tileable(SIZE, 10, 4, seed=2402)
    fine = fbm_tileable(SIZE, 48, 3, seed=2403)
    t = np.clip(0.45 * grain + 0.35 * mottle + 0.20 * fine, 0.0, 1.0)
    albedo = lerp_color(t, (0.48, 0.28, 0.15), (0.72, 0.46, 0.25))
    rough = np.clip(0.26 + 0.14 * (1.0 - grain) + 0.06 * (1.0 - mottle), 0.20, 0.46)
    metal = np.full((SIZE, SIZE), 0.92)
    height = 0.45 * grain + 0.35 * mottle + 0.20 * fine
    ao = 0.88 + 0.12 * mottle
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.7), {}


def gen_cast_iron_housing():
    sand = fbm_tileable(SIZE, 36, 5, seed=2501)
    macro = fbm_tileable(SIZE, 6, 4, seed=2502)
    speck = fbm_tileable(SIZE, 80, 3, seed=2503)
    val = np.clip(0.14 + 0.09 * macro + 0.06 * sand + 0.03 * speck, 0.10, 0.30)
    albedo = np.stack([val * 0.96, val * 0.99, val * 1.05], axis=-1)
    rough = np.clip(0.52 + 0.18 * (1.0 - macro) + 0.08 * sand, 0.44, 0.78)
    metal = np.clip(0.84 - 0.18 * (1.0 - sand), 0.62, 0.90)
    height = 0.45 * sand + 0.35 * macro + 0.20 * speck
    ao = 0.78 + 0.22 * sand
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=2.6), {}


def gen_anodized_aluminum_dark():
    blast = fbm_tileable(SIZE, 48, 4, seed=2601)
    macro = fbm_tileable(SIZE, 5, 3, seed=2602)
    brush = anisotropic_fbm(SIZE, 4, 48, 3, seed=2603)
    t = np.clip(0.45 * blast + 0.35 * brush + 0.20 * macro, 0.0, 1.0)
    albedo = lerp_color(t, (0.14, 0.16, 0.19), (0.24, 0.27, 0.31))
    rough = np.clip(0.32 + 0.12 * (1.0 - brush) + 0.06 * blast, 0.26, 0.48)
    metal = np.full((SIZE, SIZE), 0.88)
    height = 0.50 * blast + 0.35 * brush + 0.15 * macro
    ao = np.full((SIZE, SIZE), 0.94)
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.2), {}


def gen_anodized_aluminum_cobalt():
    blast = fbm_tileable(SIZE, 44, 4, seed=2701)
    brush = anisotropic_fbm(SIZE, 4, 56, 3, seed=2702)
    macro = fbm_tileable(SIZE, 5, 3, seed=2703)
    t = np.clip(0.45 * brush + 0.35 * blast + 0.20 * macro, 0.0, 1.0)
    albedo = lerp_color(t, (0.12, 0.28, 0.56), (0.20, 0.42, 0.76))
    rough = np.clip(0.28 + 0.12 * (1.0 - brush) + 0.06 * blast, 0.22, 0.44)
    metal = np.full((SIZE, SIZE), 0.89)
    height = 0.50 * brush + 0.35 * blast + 0.15 * macro
    ao = np.full((SIZE, SIZE), 0.95)
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.1), {}


def gen_oxide_black_steel():
    grain = anisotropic_fbm(SIZE, 4, 60, 4, seed=2801)
    pit = fbm_tileable(SIZE, 28, 4, seed=2802)
    macro = fbm_tileable(SIZE, 6, 3, seed=2803)
    t = np.clip(0.50 * grain + 0.30 * pit + 0.20 * macro, 0.0, 1.0)
    albedo = lerp_color(t, (0.07, 0.08, 0.10), (0.14, 0.16, 0.20))
    rough = np.clip(0.36 + 0.16 * (1.0 - grain) + 0.08 * pit, 0.30, 0.58)
    metal = np.full((SIZE, SIZE), 0.84)
    height = 0.50 * grain + 0.35 * pit + 0.15 * macro
    ao = 0.84 + 0.16 * pit
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=1.6), {}


def gen_matte_nitrile_rubber():
    mold = fbm_tileable(SIZE, 40, 4, seed=2901)
    macro = fbm_tileable(SIZE, 6, 3, seed=2902)
    fine = fbm_tileable(SIZE, 96, 2, seed=2903)
    t = np.clip(0.45 * mold + 0.35 * fine + 0.20 * macro, 0.0, 1.0)
    albedo = lerp_color(t, (0.08, 0.09, 0.10), (0.15, 0.16, 0.18))
    rough = np.clip(0.72 + 0.14 * (1.0 - mold), 0.64, 0.90)
    metal = np.zeros((SIZE, SIZE))
    height = 0.45 * mold + 0.40 * fine + 0.15 * macro
    ao = 0.86 + 0.14 * mold
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=2.0), {}


def gen_ceramic_bearing_white():
    polish = fbm_tileable(SIZE, 16, 3, seed=3001)
    fine = fbm_tileable(SIZE, 64, 2, seed=3002)
    t = np.clip(0.65 * polish + 0.35 * fine, 0.0, 1.0)
    albedo = lerp_color(t, (0.78, 0.79, 0.81), (0.91, 0.92, 0.93))
    rough = np.clip(0.14 + 0.08 * (1.0 - polish), 0.10, 0.24)
    metal = np.zeros((SIZE, SIZE))
    height = 0.65 * polish + 0.35 * fine
    ao = np.full((SIZE, SIZE), 0.98)
    extra = {
        "clearcoat": 0.65,
        "clearcoat_roughness": 0.06,
    }
    return to_rgb_u8(albedo), pack_mr(ao, rough, metal), height_to_normal(height, strength=0.7), extra


GENERATORS = [
    ("machined_steel", "Precision Machined C45 Steel", gen_machined_steel),
    ("hardened_chrome", "Mirror-Honed Hardened Chrome Shafting", gen_hardened_chrome),
    ("brushed_brass", "Brushed C360 Clockwork Brass", gen_brushed_brass),
    ("phosphor_bronze", "High-Load Phosphor Bronze Gear Alloy", gen_phosphor_bronze),
    ("cast_iron_housing", "Sand-Cast Charcoal Machinery Iron", gen_cast_iron_housing),
    ("anodized_aluminum_dark", "Bead-Blasted Dark Anodized 6061 Aluminum", gen_anodized_aluminum_dark),
    ("anodized_aluminum_cobalt", "Cobalt Blue Anodized 6061 Aluminum", gen_anodized_aluminum_cobalt),
    ("oxide_black_steel", "Black-Oxide High-Tensile Steel", gen_oxide_black_steel),
    ("matte_nitrile_rubber", "Molded Nitrile Elastomer", gen_matte_nitrile_rubber),
    ("ceramic_bearing_white", "Precision Silicon-Nitride White Ceramic", gen_ceramic_bearing_white),
]


def save_jpeg_and_hash(arr: np.ndarray, path: Path, quality: int = 86, subsampling: int = 0):
    img = Image.fromarray(arr, mode="RGB")
    img.save(path, format="JPEG", quality=quality, subsampling=subsampling, optimize=True)
    raw = path.read_bytes()
    return {
        "file": path.name,
        "mime": "image/jpeg",
        "width": SIZE,
        "height": SIZE,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main():
    MAT_DIR.mkdir(parents=True, exist_ok=True)
    materials_out = {}
    allowed_hashes = {}

    for mat_id, title, fn in GENERATORS:
        albedo, mr, normal, extra = fn()
        rec_alb = save_jpeg_and_hash(albedo, MAT_DIR / f"{mat_id}_albedo.jpg", quality=86, subsampling=0)
        rec_mr = save_jpeg_and_hash(mr, MAT_DIR / f"{mat_id}_mr.jpg", quality=86, subsampling=0)
        rec_nrm = save_jpeg_and_hash(normal, MAT_DIR / f"{mat_id}_normal.jpg", quality=86, subsampling=0)

        materials_out[mat_id] = {
            "id": mat_id,
            "title": title,
            "textures": {
                "albedo": rec_alb,
                "metallic_roughness": rec_mr,
                "normal": rec_nrm,
            },
            "properties": extra,
        }
        for role, rec in [("albedo", rec_alb), ("metallic_roughness", rec_mr), ("normal", rec_nrm)]:
            allowed_hashes[rec["sha256"]] = {
                "material": mat_id,
                "role": role,
                "file": rec["file"],
                "bytes": rec["bytes"],
            }

    manifest = {
        "kit": "gear-museum",
        "version": 1,
        "licence": "CC0-1.0",
        "material_count": len(materials_out),
        "texture_count": len(allowed_hashes),
        "materials": materials_out,
        "allowed_sha256": allowed_hashes,
    }
    manifest_path = MAT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total_kb = sum(v["bytes"] for v in allowed_hashes.values()) / 1024.0
    print(f"Generated {len(materials_out)} materials ({len(allowed_hashes)} JPEGs, {total_kb:.1f} KiB total) -> {manifest_path}")


if __name__ == "__main__":
    main()
