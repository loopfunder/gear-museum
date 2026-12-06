#!/usr/bin/env python3
"""
4-View Cycles Quality Gauntlet & Hero Thumbnail Renderer for gear-museum.

Imports the actual exported `parts/<id>/part.gltf`, places it on a precision dark
cast-iron/slate inspection bench under studio+sky three-point Cycles lighting + AgX,
renders 4 camera angles via Cycles (Apple Metal GPU if available):
  1. HERO 3/4
  2. OPPOSITE 3/4
  3. LOW DRAMATIC ANGLE
  4. MACRO GEAR TOOTH / MATERIAL CLOSE-UP

Outputs:
  - `renders/contact-<id>.png` (2x2 contact sheet PNG)
  - `thumbs/<id>.jpg` (800x600 JPEG of the HERO 3/4 view when --thumb is set or default)

Usage:
  blender --background --factory-startup --python-exit-code 1 \
    --python tools/render_gauntlet.py -- parts/k001 [--out renders/contact-k001.png] [--thumb thumbs/k001.jpg]
"""

import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix

sys.dont_write_bytecode = True


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:]
    part_dir = Path(args[0]).resolve()
    repo_root = part_dir.parent.parent
    out_path = repo_root / "renders" / f"contact-{part_dir.name}.png"
    thumb_path = repo_root / "thumbs" / f"{part_dir.name}.jpg"
    if "--out" in args:
        out_path = Path(args[args.index("--out") + 1]).resolve()
    if "--thumb" in args:
        thumb_path = Path(args[args.index("--thumb") + 1]).resolve()
    samples = 48
    if "--samples" in args:
        samples = int(args[args.index("--samples") + 1])
    return part_dir, out_path, thumb_path, samples


def configure_cycles(scene, width: int, height: int, samples: int):
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4

    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        has_gpu = any(d.type == "METAL" for d in prefs.devices)
        if has_gpu:
            for d in prefs.devices:
                d.use = d.type == "METAL"
            scene.cycles.device = "GPU"
        else:
            scene.cycles.device = "CPU"
    except Exception:
        scene.cycles.device = "CPU"

    scene.view_settings.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "AgX - High Contrast", "None"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    scene.view_settings.exposure = -0.35


def setup_studio_world(scene):
    world = bpy.data.worlds.new("WorkshopStudio")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.25

    sky = nt.nodes.new("ShaderNodeTexSky")
    for stype in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING"):
        try:
            sky.sky_type = stype
            break
        except Exception:
            continue
    sky.sun_disc = True
    sky.sun_size = math.radians(1.2)
    sky.sun_intensity = 0.85
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(115.0)
    sky.altitude = 100.0
    sky.air_density = 1.2
    if hasattr(sky, "aerosol_density"):
        sky.aerosol_density = 1.2
    elif hasattr(sky, "dust_density"):
        sky.dust_density = 1.2

    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def _bench_material(name: str, base_rgba, metallic: float, roughness: float):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_inspection_bench(radius: float, repo_root: Path):
    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((0, 0, -0.05)) @ Matrix.Diagonal((radius * 30.0, radius * 30.0, 0.10, 1.0)),
    )
    mesh = bpy.data.meshes.new("_gauntlet_bench")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("_gauntlet_bench", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(_bench_material("_gauntlet_bench_mat", (0.14, 0.15, 0.17, 1.0), 0.15, 0.72))

    pad = max(0.24, radius * 1.65)
    bm_p = bmesh.new()
    bmesh.ops.create_cube(
        bm_p,
        size=1.0,
        matrix=Matrix.Translation((0, 0, -0.008)) @ Matrix.Diagonal((pad * 2.0, pad * 2.0, 0.015, 1.0)),
    )
    mp = bpy.data.meshes.new("_gauntlet_plate")
    bm_p.to_mesh(mp)
    bm_p.free()
    op = bpy.data.objects.new("_gauntlet_plate", mp)
    bpy.context.collection.objects.link(op)
    op.data.materials.append(_bench_material("_gauntlet_plate_mat", (0.07, 0.08, 0.095, 1.0), 0.65, 0.42))


def compute_part_bounds(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in objs:
        if o.type != "MESH":
            continue
        tris += sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
        for corner in o.bound_box:
            wc = o.matrix_world @ Vector(corner)
            mins.x = min(mins.x, wc.x)
            mins.y = min(mins.y, wc.y)
            mins.z = min(mins.z, wc.z)
            maxs.x = max(maxs.x, wc.x)
            maxs.y = max(maxs.y, wc.y)
            maxs.z = max(maxs.z, wc.z)
    center = (mins + maxs) * 0.5
    size = maxs - mins
    radius = max(0.05, max(size.x, size.y, size.z) * 0.5)
    return mins, maxs, center, size, radius, tris


def aim_camera(cam_obj, loc, target, lens_mm=50.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens_mm
    cam_obj.data.clip_start = 0.01
    cam_obj.data.clip_end = 100.0


def add_area_light(name, loc, target, energy, color, size):
    ldata = bpy.data.lights.new(name, type="AREA")
    ldata.energy = energy
    ldata.color = color
    ldata.size = size
    lobj = bpy.data.objects.new(name, ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = Vector(loc)
    lobj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lobj


def main():
    part_dir, out_path, thumb_path, samples = parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    gltf_path = part_dir / "part.gltf"
    meta = json.loads((part_dir / "part.json").read_text(encoding="utf-8"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_cycles(scene, 800, 600, samples)
    setup_studio_world(scene)

    bpy.ops.import_scene.gltf(filepath=str(gltf_path))
    part_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mins, maxs, center, size, radius, tris = compute_part_bounds(part_objs)

    add_inspection_bench(radius, repo_root)

    # Studio three-point key/fill/rim lighting calibrated to part radius
    add_area_light(
        "KeyWarm",
        (center.x + radius * 3.0, center.y - radius * 2.8, center.z + radius * 3.2),
        center,
        energy=180.0 * (radius * radius),
        color=(1.0, 0.94, 0.86),
        size=radius * 2.2,
    )
    add_area_light(
        "FillCool",
        (center.x - radius * 3.2, center.y - radius * 1.4, center.z + radius * 2.2),
        center,
        energy=90.0 * (radius * radius),
        color=(0.76, 0.86, 1.0),
        size=radius * 3.0,
    )
    add_area_light(
        "RimBack",
        (center.x - radius * 1.8, center.y + radius * 3.4, center.z + radius * 2.4),
        center,
        energy=140.0 * (radius * radius),
        color=(0.95, 0.97, 1.0),
        size=radius * 2.0,
    )

    cam_data = bpy.data.cameras.new("GauntletCam")
    cam_obj = bpy.data.objects.new("GauntletCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    d_hero = max(radius * 3.05, max(size.x, size.y) * 1.75 + size.z * 0.85)
    views = [
        (
            "1. HERO 3/4",
            (center.x + d_hero * 0.70, center.y - d_hero * 0.78, center.z + max(size.z * 0.95, radius * 1.15)),
            (center.x, center.y, center.z * 0.92),
            48.0,
        ),
        (
            "2. OPPOSITE 3/4",
            (center.x - d_hero * 0.76, center.y + d_hero * 0.74, center.z + max(size.z * 0.95, radius * 1.15)),
            (center.x, center.y, center.z * 0.92),
            48.0,
        ),
        (
            "3. LOW SIDE ELEVATION",
            (center.x - d_hero * 0.65, center.y - d_hero * 0.86, max(0.03, center.z * 0.70)),
            (center.x, center.y, center.z * 0.95),
            42.0,
        ),
        (
            "4. MACRO TOOTH / MATERIAL",
            (center.x + radius * 1.32, center.y - radius * 1.38, center.z + max(size.z * 0.38, radius * 0.55)),
            (center.x + size.x * 0.08, center.y - size.y * 0.08, center.z),
            65.0,
        ),
    ]

    tmp_dir = Path(tempfile.mkdtemp(prefix=f"gauntlet_{part_dir.name}_"))
    try:
        quad_paths = []
        for idx, (label, loc, target, lens) in enumerate(views):
            aim_camera(cam_obj, loc, target, lens_mm=lens)
            qp = tmp_dir / f"v{idx}.png"
            scene.render.filepath = str(qp)
            bpy.ops.render.render(write_still=True)
            quad_paths.append((label, str(qp)))

        out_path.parent.mkdir(parents=True, exist_ok=True)
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({
            "slot": meta["slot"],
            "title": meta["title"],
            "tris": tris,
            "size": [round(size.x, 3), round(size.y, 3), round(size.z, 3)],
            "quads": quad_paths,
            "out": str(out_path),
            "thumb": str(thumb_path),
        })
        compose_code = """
import json, sys
from PIL import Image, ImageDraw, ImageFont

cfg = json.loads(sys.argv[1])
W, H = 800, 600
HEADER = 54
sheet = Image.new("RGB", (W * 2, H * 2 + HEADER), (16, 18, 22))
draw = ImageDraw.Draw(sheet)

try:
    font_lg = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
    font_sm = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
except Exception:
    font_lg = ImageFont.load_default()
    font_sm = ImageFont.load_default()

title = f"{cfg['slot'].upper()} — {cfg['title']}   |   {cfg['tris']:,} tris   |   {cfg['size'][0]}m × {cfg['size'][1]}m × {cfg['size'][2]}m   |   Cycles Metal AgX"
draw.text((18, 15), title, fill=(242, 236, 224), font=font_lg)

for idx, (label, path) in enumerate(cfg["quads"]):
    im = Image.open(path).convert("RGB").resize((W, H))
    if idx == 0 and cfg.get("thumb"):
        im.save(cfg["thumb"], format="JPEG", quality=90, optimize=True)
    ox = (idx % 2) * W
    oy = HEADER + (idx // 2) * H
    sheet.paste(im, (ox, oy))
    draw.rectangle([ox + 12, oy + 12, ox + 280, oy + 40], fill=(16, 18, 22))
    draw.text((ox + 20, oy + 18), label, fill=(240, 218, 178), font=font_sm)

draw.line([(W, HEADER), (W, HEADER + H * 2)], fill=(44, 48, 56), width=2)
draw.line([(0, HEADER + H), (W * 2, HEADER + H)], fill=(44, 48, 56), width=2)
draw.line([(0, HEADER), (W * 2, HEADER)], fill=(64, 68, 78), width=2)

sheet.save(cfg["out"], format="PNG", optimize=True)
print("Saved contact sheet & thumb:", cfg["out"], cfg.get("thumb"))
"""
        subprocess.run(["python3", "-c", compose_code, payload], check=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
