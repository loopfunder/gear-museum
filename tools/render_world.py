#!/usr/bin/env python3
"""
Composed Workbench Hero Shot Renderer for gear-museum.
Imports the 14 built parametric mechanical parts (k001..k014), arranges them on a
machined cast-iron inspection table at z = 0.0 (zero overlaps), and renders:
  - shots/world.jpg (1600x1000)
  - shots/world-mobile.jpg (800x600)
  - shots/cover.jpg (1200x630)
  - shots/cover-small.jpg (640x360)

Usage:
  blender --background --factory-startup --python-exit-code 1 \
    --python tools/render_world.py [-- --samples 48]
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
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    samples = 48
    if "--samples" in args:
        samples = int(args[args.index("--samples") + 1])
    return samples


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


def setup_world(scene):
    world = bpy.data.worlds.new("GearMuseumWorkbench")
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
    sky.sun_size = math.radians(1.0)
    sky.sun_intensity = 0.90
    sky.sun_elevation = math.radians(24.0)
    sky.sun_rotation = math.radians(110.0)
    sky.altitude = 100.0
    sky.air_density = 1.25
    if hasattr(sky, "aerosol_density"):
        sky.aerosol_density = 1.35
    elif hasattr(sky, "dust_density"):
        sky.dust_density = 1.35

    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_workbench(repo_root: Path):
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from kit.lib.materials import load_material, apply_box_uv

    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.02)) @ Matrix.Diagonal((4.0, 4.0, 0.04, 1.0)),
    )
    mesh = bpy.data.meshes.new("_workbench_table")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=2.5)
    obj = bpy.data.objects.new("_workbench_table", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(load_material("cast_iron_housing"))

    bm_pad = bmesh.new()
    bmesh.ops.create_cube(
        bm_pad, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.004)) @ Matrix.Diagonal((1.06, 0.68, 0.008, 1.0)),
    )
    mp = bpy.data.meshes.new("_workbench_pad")
    bm_pad.to_mesh(mp)
    bm_pad.free()
    apply_box_uv(mp, scale=4.0)
    op = bpy.data.objects.new("_workbench_pad", mp)
    bpy.context.collection.objects.link(op)
    op.data.materials.append(load_material("anodized_aluminum_dark"))


def add_area_light(name, loc, target, energy, color, size):
    ldata = bpy.data.lights.new(name, type="AREA")
    ldata.energy = energy
    ldata.color = color
    ldata.size = size
    lobj = bpy.data.objects.new(name, ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = Vector(loc)
    lobj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def main():
    samples = parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_cycles(scene, 1600, 1000, samples)
    setup_world(scene)
    add_workbench(repo_root)

    # Curated non-overlapping layout (x, y, z_rot_deg)
    layout = [
        ("k007", (-0.30, 0.16, 15.0)),
        ("k003", (-0.08, 0.17, -8.0)),
        ("k006", (0.14, 0.16, -25.0)),
        ("k014", (0.33, 0.15, 18.0)),

        ("k005", (-0.31, -0.01, 12.0)),
        ("k009", (-0.13, 0.00, -18.0)),
        ("k010", (0.07, -0.01, 10.0)),
        ("k004", (0.25, -0.01, -14.0)),
        ("k011", (0.39, -0.01, -30.0)),

        ("k001", (-0.30, -0.18, 8.0)),
        ("k002", (-0.16, -0.18, 24.0)),
        ("k008", (-0.03, -0.18, 0.0)),
        ("k012", (0.13, -0.18, 12.0)),
        ("k013", (0.30, -0.18, -12.0)),
    ]

    for slot_id, (px, py, yaw_deg) in layout:
        gltf_path = repo_root / "parts" / slot_id / "part.gltf"
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(gltf_path))
        added = [o for o in bpy.context.scene.objects if o not in before]
        roots = [o for o in added if o.parent is None]
        for r in roots:
            r.location = (r.location.x + px, r.location.y + py, r.location.z)
            r.rotation_euler = (r.rotation_euler.x, r.rotation_euler.y, r.rotation_euler.z + math.radians(yaw_deg))

    target = Vector((0.03, -0.02, 0.02))
    add_area_light("KeyWarm", (0.95, -0.85, 0.90), target, 45.0, (1.0, 0.93, 0.84), 0.75)
    add_area_light("FillCool", (-0.90, -0.55, 0.65), target, 24.0, (0.76, 0.86, 1.0), 0.95)
    add_area_light("RimBack", (-0.30, 0.95, 0.70), target, 35.0, (0.96, 0.98, 1.0), 0.70)

    cam_data = bpy.data.cameras.new("WorldCam")
    cam_obj = bpy.data.objects.new("WorldCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    cam_obj.location = Vector((0.14, -0.98, 0.56))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = 45.0
    cam_obj.data.clip_start = 0.02
    cam_obj.data.clip_end = 50.0

    tmp_dir = Path(tempfile.mkdtemp(prefix="gm_world_"))
    try:
        hero_png = tmp_dir / "world.png"
        scene.render.filepath = str(hero_png)
        bpy.ops.render.render(write_still=True)

        shots_dir = repo_root / "shots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        conv = """
import sys
from pathlib import Path
from PIL import Image

im = Image.open(sys.argv[1]).convert("RGB")
shots = Path(sys.argv[2])
im.save(shots / "world.jpg", format="JPEG", quality=92, optimize=True)

# 800x600 center-crop for world-mobile
w, h = im.size
crop_w = int(h * 800 / 600)
left = (w - crop_w) // 2
im.crop((left, 0, left + crop_w, h)).resize((800, 600), Image.LANCZOS).save(shots / "world-mobile.jpg", format="JPEG", quality=90, optimize=True)

# 1200x630 OG cover + 640x360 cover-small
crop_h = int(w * 630 / 1200)
top = max(0, (h - crop_h) // 2)
cover = im.crop((0, top, w, top + crop_h)).resize((1200, 630), Image.LANCZOS)
cover.save(shots / "cover.jpg", format="JPEG", quality=90, optimize=True)
im.resize((640, 400), Image.LANCZOS).crop((0, 20, 640, 380)).save(shots / "cover-small.jpg", format="JPEG", quality=88, optimize=True)
print("Saved world/cover shots to", shots)
"""
        subprocess.run(["python3", "-c", conv, str(hero_png), str(shots_dir)], check=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
