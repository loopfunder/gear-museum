#!/usr/bin/env python3
"""Render current Gear Museum exhibits on a graduated, three-level inspection bench.

    blender -b --factory-startup -t 2 --python-exit-code 1 \
        --python tools/render_world.py -- --samples 48

Use --proof for a quick single framing check. Placement comes from the viewer.
Set --device CUDA, METAL or OPTIX to use a supported local Cycles device.
"""
import argparse
import math
import re
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "shots"


def settings():
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--device", choices=["CUDA", "METAL", "OPTIX", "CPU"], default="CPU")
    return parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])


def setup(args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 94
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .012
    scene.cycles.max_bounces = 6
    scene.cycles.glossy_bounces = 4
    if args.device != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = args.device
        prefs.get_devices()
        for device in prefs.devices:
            device.use = device.type == args.device
        if any(device.use for device in prefs.devices):
            scene.cycles.device = "GPU"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("Evening gallery")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.54, .69, .95, 1)
    bg.inputs["Strength"].default_value = .24
    scene.frame_set(0)
    return scene


def shader(name, rgb, metallic, roughness, grain=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    graph = mat.node_tree
    bs = graph.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*rgb, 1)
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Roughness"].default_value = roughness
    if grain:
        coord = graph.nodes.new("ShaderNodeTexCoord")
        noise = graph.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 960
        noise.inputs["Detail"].default_value = 3
        graph.links.new(coord.outputs["Object"], noise.inputs["Vector"])
        relief = graph.nodes.new("ShaderNodeBump")
        relief.inputs["Strength"].default_value = grain
        relief.inputs["Distance"].default_value = .00008
        graph.links.new(noise.outputs["Fac"], relief.inputs["Height"])
        graph.links.new(relief.outputs["Normal"], bs.inputs["Normal"])
    return mat


def solid(name, bm, mat, radius):
    if radius:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=radius, segments=4, affect="EDGES")
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def block(name, shape, xyz, radius, mat):
    bm = bmesh.new()
    m = Matrix.Translation(xyz) @ Matrix.Diagonal((*shape, 1))
    bmesh.ops.create_cube(bm, size=1, matrix=m)
    return solid(name, bm, mat, radius)


def height(y):
    return .046 if y > .260 else .023 if y > .077 else 0


def table():
    slate = shader("Blue-black enamel", (.009, .016, .026), .32, .53, .25)
    iron = shader("Burnished iron", (.054, .078, .102), .68, .32, .14)
    brass = shader("Rule inlay", (.62, .345, .105), .79, .31)
    coal = shader("Shadow line", (.009, .014, .024), .19, .61)
    steel = shader("Countersunk pins", (.28, .31, .37), .84, .24)
    block("Dark studio floor", (8, 8, .04), (0, 0, -.094), 0, coal)
    block("Bench casting", (1.040, .954, .066), (.035, .168, -.041), .012, iron)
    block("Perimeter reveal", (1.026, .940, .0025), (.035, .168, -.009), .001, brass)
    rows = [(-.295, .056), (.059, .258), (.261, .630)]
    for low, high in rows:
        y = (low + high)/2
        z = height(y)
        block("Bed", (1.018, high-low, z+.010), (.035, y, (z-.010)/2), .003, slate)
        block("Front undercut", (1.006, .001, .0021), (.035, low, z-.005), .00024, brass)
        for x in (-.458, .528):
            block("Edge line", (.0011, high-low-.025, .0001), (x, y, z), 0, brass)
            for h in (low+.014, high-.014):
                bm = bmesh.new()
                bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=36,
                    radius1=.005, radius2=.005, depth=.0018, matrix=Matrix.Translation((x,h,z+.00025)))
                solid("Fastener",bm,steel,.00036)
                slot = block("Slot", (.0065, .00096, .00010), (0,0,0), 0, coal)
                slot.location = (x, h, z+.00114)
                slot.rotation_euler.z = x*2+h
    # Millimetre marks cross the foreground. The two longer intervals are 5 and 10 mm.
    bm = bmesh.new()
    for n in range(-470,471):
        length = .007 if n%10 == 0 else .0045 if n%5 == 0 else .0022
        m = Matrix.Translation((.035+.001*n, -.276+length/2, 0))
        bmesh.ops.create_cube(bm, size=1, matrix=m @ Matrix.Diagonal((.00024,length,.00006,1)))
    solid("Graduations",bm,brass,0)
    block("Datum", (.944, .00045, .0001), (.035, -.276, 0), 0, brass)


def mounts():
    """Read only numeric layout rows from the local display adapter."""
    code = (ROOT/"src"/"shared-viewer.js").read_text(encoding="utf8")
    pattern = r"\b(k\d{3})\s*:\s*\[\s*([-.\d]+),\s*([-.\d]+),\s*([-.\d]+)\s*\]"
    layout = {name: (float(x), float(y), float(yaw)) for name,x,y,yaw in re.findall(pattern, code)}
    paths = sorted((ROOT/"parts").glob("k[0-9][0-9][0-9]/part.gltf"))
    missing = [f.parent.name for f in paths if f.parent.name not in layout]
    if missing:
        raise ValueError("Add workbench slots in shared-viewer.js first: " + ", ".join(missing))
    for path in paths:
        name = path.parent.name
        x,y,yaw = layout[name]
        # First shelf gains room for the feet of the two assemblies at either edge.
        if -.09 < y < .075:
            y -= .015
        # Separate the crank and reduction wheel silhouettes from this camera.
        x += {"k030": .055, "k021": -.034}.get(name, 0)
        objects = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        added = set(bpy.context.scene.objects)-objects
        roots = [obj for obj in added if obj.parent is None]
        point = [obj.matrix_world @ v.co for obj in added if obj.type == "MESH" for v in obj.data.vertices]
        low = Vector(min(p[k] for p in point) for k in range(3))
        high = Vector(max(p[k] for p in point) for k in range(3))
        middle = (low+high)/2
        middle.z = low.z
        # Transform the whole scene hierarchy, including animated shafts and linked meshes.
        base = bpy.data.objects.new(name + " assembly", None)
        bpy.context.collection.objects.link(base)
        for obj in roots:
            obj.parent = base
        base.matrix_world = (Matrix.Translation((x,y,height(y)))
                             @ Matrix.Rotation(math.radians(yaw),4,"Z")
                             @ Matrix.Translation(-middle))
        far = [base.matrix_world @ v for v in point]
        low_y,high_y = min(v.y for v in far),max(v.y for v in far)
        print("Bound",name,round(low_y,5),round(high_y,5),height(y))
        yield name, added


def lighting():
    target = Vector((.03,.12,.034))
    def panel(name, xyz, power, width, length, color):
        data = bpy.data.lights.new(name, "AREA")
        data.shape = "RECTANGLE"
        data.size = width
        data.size_y = length
        data.energy = power
        data.color = color
        obj = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(obj)
        obj.location = xyz
        obj.rotation_euler = (target-obj.location).to_track_quat("-Z","Y").to_euler()
    panel("North skylight", (-.65,-.54,.78), 34, .90, .59, (1,.86,.67))
    panel("Long reflection", (.35, .92, .38), 13, 1.32, .13, (.69,.81,1))
    panel("Cool edge", (.88,-.26,.37), 21, .125, .99, (.57,.76,1))
    panel("Warm edge", (-.75,.56,.31), 11, .15, .84, (1,.63,.36))
    panel("Front bounce", (-.07,-.84,.21), 13, .82, .23, (.69,.79,1))
    panel("Crown", (.15,.29,1.29), 19, .60,.08, (1,.99,.95))


def shot(scene, cloud, name, w,h, azimuth, elevation, lens):
    data = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name,data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    data.clip_start = .005
    data.lens = lens
    target = Vector((.035,.17,.043))
    a,b = math.radians(azimuth),math.radians(elevation)
    direction = Vector((math.sin(a)*math.cos(b),-math.cos(a)*math.cos(b),math.sin(b)))
    q = (-direction).to_track_quat("-Z","Y")
    cam.rotation_euler = q.to_euler()
    for _ in range(5):
        pts = [q.conjugated() @ (p-target) for p in cloud]
        d = max(max(abs(p.x),abs(p.y)*w/h)*2*lens/data.sensor_width*1.118+p.z for p in pts)
        dx,dy = [sum(f(p[i]/(d-p.z) for p in pts) for f in (min,max))*.5*d for i in range(2)]
        target += q @ Vector((dx,dy,0))
    cam.location = target+d*direction
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.filepath = str(SHOTS/(name+".jpg"))
    bpy.ops.render.render(write_still=True)


def main():
    args = settings()
    SHOTS.mkdir(exist_ok=True)
    scene = setup(args)
    groups = dict(mounts())
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ Vector(corner) for group in groups.values()
              for obj in group if obj.type == "MESH" for corner in obj.bound_box]
    print("Exhibits", sorted(groups))
    table()
    lighting()
    if args.proof:
        shot(scene, points, "proof", 1120,700, -5,35,75)
    else:
        shot(scene, points, "world", 1920,1200, -5,35,75)
        shot(scene, points, "world-mobile", 960,720, -10,44,76)
        shot(scene, points, "cover", 1200,630, -4,30,78)
        shot(scene, points, "cover-small", 640,360, -4,31,76)


if __name__ == "__main__":
    main()
