import os
import json
import math
import subprocess
from collections import deque
import bpy
import bmesh
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
SHOTS_DIR = os.path.join(REPO_ROOT, "shots")
os.makedirs(SHOTS_DIR, exist_ok=True)

# Load real accepted gear train a027 ("Counterstep Gallery", maker ~sol-seed-e)
with open(os.path.join(REPO_ROOT, "machines", "a027.json"), "r") as f:
    machine = json.load(f)

gears = machine["gears"]
meshes = machine["meshes"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Cycles Metal GPU
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    has_gpu = False
    for d in prefs.devices:
        if d.type == "METAL":
            d.use = True
            has_gpu = True
        else:
            d.use = False
    scene.cycles.device = "GPU" if has_gpu else "CPU"
except Exception:
    scene.cycles.device = "CPU"

scene.cycles.samples = 180
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 5

scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    scene.view_settings.look = "None"
scene.view_settings.exposure = -0.85

scene.render.resolution_x = 1600
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 94


def srgb_to_linear(hex_str):
    h = hex_str.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    def conv(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (conv(r), conv(g), conv(b), 1.0)


def make_metal(name, hex_color, roughness=0.22, metallic=1.0, bump_scale=350.0, bump_str=0.035, radial=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb_to_linear(hex_color)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    tc = nt.nodes.new("ShaderNodeTexCoord")
    if radial:
        # Fine lathe-turned concentric brushing on gear faces
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "RINGS"
        wave.rings_direction = "Z"
        wave.inputs["Scale"].default_value = 48.0
        wave.inputs["Distortion"].default_value = 0.6
        wave.inputs["Detail"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

        rmap = nt.nodes.new("ShaderNodeMapRange")
        rmap.inputs["To Min"].default_value = max(0.08, roughness - 0.06)
        rmap.inputs["To Max"].default_value = min(0.65, roughness + 0.08)
        nt.links.new(wave.outputs["Fac"], rmap.inputs["Value"])
        nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.00015
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    elif bump_str > 0:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.0002
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_ruby_mat(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb_to_linear("#A61233")
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["IOR"].default_value = 1.77
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.72
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.8
    return mat


# Materials
mat_plate = make_metal("BluedSlatePlate", "#1C232B", roughness=0.38, metallic=0.88, bump_scale=280.0, bump_str=0.05)
mat_brass = make_metal("WatchBrass", "#D6A844", roughness=0.21, metallic=1.0, bump_str=0.03, radial=True)
mat_brass_warm = make_metal("AgedBronze", "#BA7638", roughness=0.24, metallic=1.0, bump_str=0.035, radial=True)
mat_steel = make_metal("PolishedSteel", "#CBD2DA", roughness=0.14, metallic=1.0, bump_str=0.015, radial=True)
mat_blued_steel = make_metal("BluedSteel", "#213E66", roughness=0.15, metallic=1.0, bump_str=0.01)
mat_ruby = make_ruby_mat("WatchRuby")
mat_bench = make_metal("DarkWalnut", "#251C16", roughness=0.62, metallic=0.0, bump_scale=40.0, bump_str=0.08)

# Compute bounding center of a027 gears
xs = [g["x"] for g in gears]
ys = [g["y"] for g in gears]
cx_raw = (min(xs) + max(xs)) / 2.0
cy_raw = (min(ys) + max(ys)) / 2.0

# Scale: 1 JSON unit = 1.2 mm (0.0012 m) -> whole train ~110mm wide on a 145mm x 115mm horological plate
UNIT = 0.0012

# Compute exact meshing tooth phases by BFS over meshes
adj = {i: [] for i in range(len(gears))}
for a, b in meshes:
    adj[a].append(b)
    adj[b].append(a)

phases = {}
for start in range(len(gears)):
    if start in phases:
        continue
    phases[start] = 0.0
    q = deque([start])
    while q:
        u = q.popleft()
        gu = gears[u]
        for v in adj[u]:
            if v in phases:
                continue
            gv = gears[v]
            theta = math.atan2(gv["y"] - gu["y"], gv["x"] - gu["x"])
            phases[v] = (theta + math.pi) + (theta - phases[u]) * (gu["teeth"] / gv["teeth"]) - math.pi / gv["teeth"]
            q.append(v)


def create_gear_mesh(name, teeth, module_m, thickness, bore_r, has_spokes=True):
    # High-craft involute-profile gear with solid rim, recessed web or carved spokes, and chamfered faces
    rp = 0.5 * teeth * module_m
    ra = rp + 0.86 * module_m
    rf = max(bore_r * 1.45, rp - 1.05 * module_m)

    # Outer tooth ring polygon: 4 points per tooth (root_L, tip_L, tip_R, root_R)
    step = 2.0 * math.pi / teeth
    outer_pts = []
    for k in range(teeth):
        a0 = k * step
        # Valley center at a0 - step/2, tooth peak centered at a0
        a_rl = a0 - step * 0.34
        a_tl = a0 - step * 0.14
        a_tr = a0 + step * 0.14
        a_rr = a0 + step * 0.34
        outer_pts.append((rf * math.cos(a_rl), rf * math.sin(a_rl)))
        outer_pts.append((ra * math.cos(a_tl), ra * math.sin(a_tl)))
        outer_pts.append((ra * math.cos(a_tr), ra * math.sin(a_tr)))
        outer_pts.append((rf * math.cos(a_rr), rf * math.sin(a_rr)))

    # Build clean closed ring from outer_pts to inner rim ring (and bore)
    bm = bmesh.new()
    n = len(outer_pts)
    r_inner_rim = rf * 0.82 if (has_spokes and teeth >= 15) else bore_r
    r_hub = max(bore_r * 2.1, rf * 0.30)

    def add_ring_prism(bm, poly_out, r_in, z0, z1):
        m = len(poly_out)
        v_ob = [bm.verts.new((x, y, z0)) for (x, y) in poly_out]
        v_ot = [bm.verts.new((x, y, z1)) for (x, y) in poly_out]
        v_ib = []
        v_it = []
        for (x, y) in poly_out:
            ang = math.atan2(y, x)
            v_ib.append(bm.verts.new((r_in * math.cos(ang), r_in * math.sin(ang), z0)))
            v_it.append(bm.verts.new((r_in * math.cos(ang), r_in * math.sin(ang), z1)))
        for i in range(m):
            j = (i + 1) % m
            bm.faces.new((v_ob[i], v_ob[j], v_ot[j], v_ot[i]))  # outer wall
            bm.faces.new((v_it[i], v_it[j], v_ib[j], v_ib[i]))  # inner wall
            bm.faces.new((v_ot[i], v_ot[j], v_it[j], v_it[i]))  # top cap
            bm.faces.new((v_ib[i], v_ib[j], v_ob[j], v_ob[i]))  # bottom cap

    if has_spokes and teeth >= 15 and r_inner_rim > r_hub * 1.25:
        # Outer toothed rim
        add_ring_prism(bm, outer_pts, r_inner_rim, -thickness / 2, thickness / 2)
        # Central hub ring (slightly taller for classic clockmaker profile)
        hub_segs = 36
        hub_out = [(r_hub * math.cos(2 * math.pi * i / hub_segs), r_hub * math.sin(2 * math.pi * i / hub_segs)) for i in range(hub_segs)]
        add_ring_prism(bm, hub_out, bore_r, -thickness * 0.62, thickness * 0.62)
        # 5 slender spokes connecting hub to outer rim
        n_spokes = 5 if teeth >= 20 else 4
        spoke_w = max(0.0014, rp * 0.12)
        spoke_t = thickness * 0.68
        for s in range(n_spokes):
            ang = 2.0 * math.pi * s / n_spokes
            ca, sa = math.cos(ang), math.sin(ang)
            nx, ny = -sa, ca
            r0 = r_hub * 0.88
            r1 = r_inner_rim * 1.04
            hw = spoke_w / 2.0
            c_pts = [
                (r0 * ca - hw * nx, r0 * sa - hw * ny),
                (r1 * ca - hw * 0.78 * nx, r1 * sa - hw * 0.78 * ny),
                (r1 * ca + hw * 0.78 * nx, r1 * sa + hw * 0.78 * ny),
                (r0 * ca + hw * nx, r0 * sa + hw * ny),
            ]
            vb = [bm.verts.new((px, py, -spoke_t / 2)) for (px, py) in c_pts]
            vt = [bm.verts.new((px, py, spoke_t / 2)) for (px, py) in c_pts]
            bm.faces.new((vt[0], vt[1], vt[2], vt[3]))
            bm.faces.new((vb[3], vb[2], vb[1], vb[0]))
            for k in range(4):
                kn = (k + 1) % 4
                bm.faces.new((vb[k], vb[kn], vt[kn], vt[k]))
    else:
        # Solid pinion/gear with subtle raised hub
        add_ring_prism(bm, outer_pts, bore_r, -thickness / 2, thickness / 2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    # Crisp horological micro-chamfer bevel
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width = min(0.00018, thickness * 0.08)
    bev.segments = 2
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(35)
    return obj


# Workbench surface
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, -0.008))
bench = bpy.context.active_object
bench.scale = (0.6, 0.5, 0.016)
bpy.ops.object.transform_apply(scale=True)
bench.data.materials.append(mat_bench)

# Dark blued-steel horological mainplate
PLATE_W = 0.140
PLATE_H = 0.120
PLATE_T = 0.0055
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, PLATE_T / 2))
plate = bpy.context.active_object
plate.name = "MainPlate"
plate.scale = (PLATE_W, PLATE_H, PLATE_T)
bpy.ops.object.transform_apply(scale=True)
pb = plate.modifiers.new("Bevel", "BEVEL")
pb.width = 0.0009
pb.segments = 3
plate.data.materials.append(mat_plate)

# 4 brass slotted watchmaker corner screws on the mainplate
for sx in (-1, 1):
    for sy in (-1, 1):
        px = sx * (PLATE_W / 2 - 0.008)
        py = sy * (PLATE_H / 2 - 0.008)
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.0032, depth=0.0018, location=(px, py, PLATE_T + 0.0007))
        sc = bpy.context.active_object
        sc.data.materials.append(mat_brass)
        bpy.ops.object.shade_smooth()
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, PLATE_T + 0.0015), rotation=(0, 0, math.radians(28 * sx)))
        sl = bpy.context.active_object
        sl.scale = (0.0056, 0.00065, 0.0005)
        bpy.ops.object.transform_apply(scale=True)
        sl.data.materials.append(mat_plate)

# Place all 14 real accepted gears of a027!
Z_L0 = PLATE_T + 0.0042
Z_L1 = PLATE_T + 0.0094
THICK_0 = 0.0034
THICK_1 = 0.0032

# Group arbors by (x, y) so compound shafts get one continuous steel arbor + jewel cap
arbors = {}
for idx, g in enumerate(gears):
    key = (g["x"], g["y"])
    arbors.setdefault(key, []).append(g["layer"])

for idx, g in enumerate(gears):
    gx = (g["x"] - cx_raw) * UNIT
    gy = -(g["y"] - cy_raw) * UNIT  # flip Y so screen orientation matches
    z = Z_L0 if g["layer"] == 0 else Z_L1
    thick = THICK_0 if g["layer"] == 0 else THICK_1
    bore = 0.0016 if g["teeth"] >= 10 else 0.0012

    gobj = create_gear_mesh(f"Gear_{idx:02d}_t{g['teeth']}", g["teeth"], UNIT, thick, bore, has_spokes=True)
    gobj.location = (gx, gy, z)
    # Note: because we negated gy, negate angle too so meshing stays exact!
    gobj.rotation_euler = (0.0, 0.0, -phases[idx])

    # Material palette: input gear warm bronze, small pinions brushed steel, main wheels satin horological brass
    if idx == machine["input"]:
        gobj.data.materials.append(mat_brass_warm)
    elif g["teeth"] <= 10:
        gobj.data.materials.append(mat_steel)
    elif g["layer"] == 1:
        gobj.data.materials.append(mat_brass_warm if idx % 2 == 0 else mat_brass)
    else:
        gobj.data.materials.append(mat_brass)

# Add steel arbors, brass bearing bosses, and ruby jewels at every gear shaft!
for (rx, ry), layers in arbors.items():
    gx = (rx - cx_raw) * UNIT
    gy = -(ry - cy_raw) * UNIT
    top_layer = max(layers)
    top_z = (Z_L1 + THICK_1 * 0.85) if top_layer == 1 else (Z_L0 + THICK_0 * 0.85)
    # Bearing bushing on plate
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.0030, depth=0.0022, location=(gx, gy, PLATE_T + 0.0011))
    bush = bpy.context.active_object
    bush.data.materials.append(mat_brass)
    bpy.ops.object.shade_smooth()
    # Steel shaft
    shaft_h = top_z - PLATE_T + 0.0014
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.00145, depth=shaft_h, location=(gx, gy, PLATE_T + shaft_h / 2))
    sh = bpy.context.active_object
    sh.data.materials.append(mat_steel)
    bpy.ops.object.shade_smooth()
    # Brass chaton collar + gleaming watch ruby cap!
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.0021, depth=0.0009, location=(gx, gy, top_z + 0.0011))
    ch = bpy.context.active_object
    ch.data.materials.append(mat_brass)
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.0012, location=(gx, gy, top_z + 0.0015))
    rj = bpy.context.active_object
    rj.scale = (1.0, 1.0, 0.55)
    rj.data.materials.append(mat_ruby)
    bpy.ops.object.shade_smooth()

# Dramatic horological studio lighting (warm watchmaker raking light + cool steel edge fill)
world = bpy.data.worlds.new("WatchWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = srgb_to_linear("#0D1116")
bg.inputs["Strength"].default_value = 0.16


def add_area_light(name, loc, target, energy, sx, sy, color):
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo


add_area_light("WarmKey", (-0.18, -0.14, 0.16), (0.0, 0.0, 0.01), 6.5, 0.24, 0.16, (1.0, 0.89, 0.72))
add_area_light("CoolFill", (0.20, -0.05, 0.15), (0.0, 0.0, 0.01), 2.8, 0.22, 0.14, (0.76, 0.88, 1.0))
add_area_light("RimEdge", (0.03, 0.22, 0.11), (0.0, 0.0, 0.01), 4.8, 0.26, 0.08, (1.0, 0.93, 0.80))

# Camera: dramatic low-3/4 macro watchmaker shot with crisp brass teeth and gentle bokeh falloff
cam_data = bpy.data.cameras.new("GearCam")
cam_data.lens = 78.0
cam_data.dof.use_dof = True
cam_data.dof.aperture_fstop = 9.0
cam_obj = bpy.data.objects.new("GearCam", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos = Vector((0.036, -0.182, 0.142))
cam_target = Vector((0.002, 0.002, 0.010))
cam_obj.location = cam_pos
cam_obj.rotation_euler = (cam_target - cam_pos).to_track_quat("-Z", "Y").to_euler()
focus_pt = Vector((0.004, -0.004, 0.013))
cam_data.dof.focus_distance = (focus_pt - cam_pos).length

blend_path = os.path.join(SCRIPT_DIR, "cover.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)

cover_path = os.path.join(SHOTS_DIR, "cover.jpg")
scene.render.filepath = cover_path
bpy.ops.render.render(write_still=True)

small_path = os.path.join(SHOTS_DIR, "cover-small.jpg")
subprocess.run(["sips", "-z", "600", "800", "-s", "format", "jpeg", "-s", "formatOptions", "90", cover_path, "--out", small_path], check=True)
print(f"Rendered {cover_path} and {small_path}")
