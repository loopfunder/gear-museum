#!/usr/bin/env python3
"""Render Cycles 5.3.0 JPEG thumbnails into thumbs/<id>.jpg for gear-museum."""
import math
import pathlib
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    raise SystemExit(
        "Usage: blender -b --factory-startup -noaudio --python tools/render_thumbs.py -- "
        "[--all | <part.gltf> <out.jpg>] [--samples N]"
    )


def configure_cycles(scene, width: int, height: int, samples: int) -> None:
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 90

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4

    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        if any(d.type == "METAL" for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == "METAL"
            scene.cycles.device = "GPU"
        else:
            scene.cycles.device = "CPU"
    except Exception:
        scene.cycles.device = "CPU"

    vt_items = [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    for look in ("AgX - Medium High Contrast", "AgX - High Contrast", "None"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    scene.view_settings.exposure = -0.35


def setup_studio_world(scene) -> None:
    world = bpy.data.worlds.new("WorkshopStudioThumb")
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
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_inspection_bench(radius: float) -> None:
    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((0, 0, -0.05)) @ Matrix.Diagonal((radius * 30.0, radius * 30.0, 0.10, 1.0)),
    )
    mesh = bpy.data.meshes.new("_thumb_bench")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("_thumb_bench", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(_bench_material("_thumb_bench_mat", (0.14, 0.15, 0.17, 1.0), 0.15, 0.72))

    pad = max(0.24, radius * 1.65)
    bm_p = bmesh.new()
    bmesh.ops.create_cube(
        bm_p,
        size=1.0,
        matrix=Matrix.Translation((0, 0, -0.008)) @ Matrix.Diagonal((pad * 2.0, pad * 2.0, 0.015, 1.0)),
    )
    mp = bpy.data.meshes.new("_thumb_plate")
    bm_p.to_mesh(mp)
    bm_p.free()
    op = bpy.data.objects.new("_thumb_plate", mp)
    bpy.context.collection.objects.link(op)
    op.data.materials.append(_bench_material("_thumb_plate_mat", (0.07, 0.08, 0.095, 1.0), 0.65, 0.42))


def compute_bounds(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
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
    return mins, maxs, center, size, radius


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


def render_one(gltf_path: pathlib.Path, out_path: pathlib.Path, samples: int = 32) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_cycles(scene, 800, 600, samples)
    setup_studio_world(scene)

    bpy.ops.import_scene.gltf(filepath=str(gltf_path))
    part_objs = [o for o in scene.objects if o.type == "MESH"]
    if not part_objs:
        raise RuntimeError(f"No meshes found in {gltf_path}")

    _, _, center, size, radius = compute_bounds(part_objs)
    add_inspection_bench(radius)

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

    cam_data = bpy.data.cameras.new("ThumbCam")
    cam_data.lens = 48.0
    cam_data.clip_start = 0.01
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("ThumbCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    d_hero = max(radius * 3.05, max(size.x, size.y) * 1.75 + size.z * 0.85)
    loc = Vector((center.x + d_hero * 0.70, center.y - d_hero * 0.78, center.z + max(size.z * 0.95, radius * 1.15)))
    target = Vector((center.x, center.y, center.z * 0.92))
    cam_obj.location = loc
    cam_obj.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()

    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"THUMB_OK: {out_path}")


samples = 32
args = list(argv)
if "--samples" in args:
    i = args.index("--samples")
    samples = int(args[i + 1])
    del args[i:i + 2]

if args and args[0] == "--all":
    root = pathlib.Path(__file__).resolve().parent.parent
    for part_dir in sorted((root / "parts").glob("k*")):
        gltf = part_dir / "part.gltf"
        if gltf.is_file():
            render_one(gltf, root / "thumbs" / f"{part_dir.name}.jpg", samples=samples)
elif len(args) >= 2:
    render_one(pathlib.Path(args[0]).resolve(), pathlib.Path(args[1]).resolve(), samples=samples)
else:
    raise SystemExit("Invalid arguments")
