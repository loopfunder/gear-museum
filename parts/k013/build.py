import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=26.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


def _add_cylinder_x(bm, radius, x0, x1, segs=48, center_yz=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=x1 - x0,
        matrix=Matrix.Translation((0.5 * (x0 + x1), center_yz[0], center_yz[1])) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
    )


def _add_sector_lobe_x(bm, x0, x1, r_in, r_out, ang_center, ang_half, segs=6):
    pts = []
    for i in range(segs + 1):
        a = ang_center - ang_half + 2.0 * ang_half * (i / segs)
        pts.append((r_out * math.cos(a), r_out * math.sin(a)))
    for i in range(segs, -1, -1):
        a = ang_center - ang_half + 2.0 * ang_half * (i / segs)
        pts.append((r_in * math.cos(a), r_in * math.sin(a)))
    v0 = [bm.verts.new((x0, y, z)) for y, z in pts]
    v1 = [bm.verts.new((x1, y, z)) for y, z in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bm.faces.new(v0[::-1])
    bm.faces.new(v1)


def _add_box_bm(bm, size_xyz, center_xyz):
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(center_xyz) @ Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0)),
    )


def _add_spin_keyframes(obj, axis_idx, turns, frame_start=1, frame_end=61, steps=8):
    obj.rotation_mode = "XYZ"
    for i in range(steps + 1):
        t = i / steps
        frame = int(round(frame_start + t * (frame_end - frame_start)))
        rot = [0.0, 0.0, 0.0]
        rot[axis_idx] = 2.0 * math.pi * turns * t
        obj.rotation_euler = tuple(rot)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    if obj.animation_data and obj.animation_data.action:
        for layer in obj.animation_data.action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "LINEAR"


def build_part():
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 61

    mat_iron = load_material("cast_iron_housing")
    mat_steel = load_material("machined_steel")
    mat_rubber = load_material("matte_nitrile_rubber")
    mat_oxide = load_material("oxide_black_steel")
    mat_chrome = load_material("hardened_chrome")

    zc = 0.042
    r_hub = 0.030

    # 1. Grounded cast-iron inspection cradle (z = 0.000 .. 0.045)
    bm_cr = bmesh.new()
    _add_box_bm(bm_cr, (0.140, 0.072, 0.010), (0.0, 0.0, 0.005))
    for sx in (-0.056, 0.056):
        _add_box_bm(bm_cr, (0.018, 0.044, zc - 0.006), (sx, 0.0, 0.5 * (zc - 0.006) + 0.005))
        _add_cylinder_x(bm_cr, 0.017, sx - 0.009, sx + 0.009, segs=36, center_yz=(0.0, zc))
    m_cr = _recalc_and_uv(bm_cr, uv_scale=16.0)
    m_cr.name = "k013_cradle_stand_mesh"
    obj_cr = bpy.data.objects.new("k013_cradle_stand", m_cr)
    bpy.context.collection.objects.link(obj_cr)
    obj_cr.data.materials.append(mat_iron)

    # 2. Stationary grounded chrome shaft stubs
    bm_sh = bmesh.new()
    _add_cylinder_x(bm_sh, 0.011, -0.070, -0.012, segs=36, center_yz=(0.0, zc))
    _add_cylinder_x(bm_sh, 0.011, 0.012, 0.070, segs=36, center_yz=(0.0, zc))
    m_sh = _recalc_and_uv(bm_sh, uv_scale=28.0)
    m_sh.name = "k013_shaft_stubs_mesh"
    obj_sh = bpy.data.objects.new("k013_shaft_stubs", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.data.materials.append(mat_chrome)

    # 3. Rotating interlocked 3-claw machined steel jaw hubs (at z = zc)
    bm_hubs = bmesh.new()
    _add_cylinder_x(bm_hubs, r_hub, -0.040, -0.012, segs=48)
    _add_cylinder_x(bm_hubs, r_hub, 0.012, 0.040, segs=48)
    for k in range(3):
        a_left = 2.0 * math.pi * k / 3.0
        a_right = a_left + math.pi / 3.0
        _add_sector_lobe_x(bm_hubs, -0.013, 0.009, 0.014, r_hub, a_left, 0.24, segs=5)
        _add_sector_lobe_x(bm_hubs, -0.009, 0.013, 0.014, r_hub, a_right, 0.24, segs=5)
    m_hubs = _recalc_and_uv(bm_hubs, uv_scale=24.0)
    m_hubs.name = "k013_jaw_hubs_mesh"
    obj_hubs = bpy.data.objects.new("k013_jaw_hubs", m_hubs)
    bpy.context.collection.objects.link(obj_hubs)
    obj_hubs.location = (0.0, 0.0, zc)
    obj_hubs.data.materials.append(mat_steel)

    # 4. 6-lobe nitrile elastomer spider insert tightly interleaved between all 6 jaws
    bm_spider = bmesh.new()
    _add_cylinder_x(bm_spider, 0.0155, -0.010, 0.010, segs=36)
    for k in range(6):
        a_lobe = (k + 0.5) * math.pi / 3.0
        _add_sector_lobe_x(bm_spider, -0.010, 0.010, 0.014, r_hub + 0.0005, a_lobe, 0.28, segs=4)
    m_spider = _recalc_and_uv(bm_spider, uv_scale=28.0)
    m_spider.name = "k013_elastomer_spider_mesh"
    obj_spider = bpy.data.objects.new("k013_elastomer_spider", m_spider)
    bpy.context.collection.objects.link(obj_spider)
    obj_spider.parent = obj_hubs
    obj_spider.data.materials.append(mat_rubber)

    # 5. Oxide-black hub clamp collars & bolts
    bm_cl = bmesh.new()
    for sx in (-0.028, 0.028):
        _add_cylinder_x(bm_cl, r_hub + 0.001, sx - 0.005, sx + 0.005, segs=48)
    m_cl = _recalc_and_uv(bm_cl, uv_scale=30.0)
    m_cl.name = "k013_clamp_collars_mesh"
    obj_cl = bpy.data.objects.new("k013_clamp_collars", m_cl)
    bpy.context.collection.objects.link(obj_cl)
    obj_cl.parent = obj_hubs
    obj_cl.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_hubs, axis_idx=0, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
