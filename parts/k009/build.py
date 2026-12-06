import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=22.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


def _make_annular_extrude_y(r_out, r_in, y0, y1, z_center, segs=48):
    bm = bmesh.new()
    v_bo, v_bi, v_to, v_ti = [], [], [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        v_bo.append(bm.verts.new((r_out * ca, y0, z_center + r_out * sa)))
        v_bi.append(bm.verts.new((r_in * ca, y0, z_center + r_in * sa)))
        v_to.append(bm.verts.new((r_out * ca, y1, z_center + r_out * sa)))
        v_ti.append(bm.verts.new((r_in * ca, y1, z_center + r_in * sa)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((v_bo[i], v_bo[j], v_to[j], v_to[i]))
        bm.faces.new((v_bi[j], v_bi[i], v_ti[i], v_ti[j]))
        bm.faces.new((v_to[i], v_to[j], v_ti[j], v_ti[i]))
        bm.faces.new((v_bo[j], v_bo[i], v_bi[i], v_bi[j]))
    return bm


def _add_cylinder_bm(bm, radius, z0, z1, segs=32, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=z1 - z0, matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _add_box_bm(bm, size_xyz, center_xyz):
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(center_xyz) @ Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0)),
    )


def _merge_bm(dst, src):
    me = bpy.data.meshes.new("_m")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)


def _add_spin_keyframes(obj, axis_idx, turns, frame_start=1, frame_end=61, steps=12):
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
    mat_brass = load_material("brushed_brass")
    mat_oxide = load_material("oxide_black_steel")
    mat_chrome = load_material("hardened_chrome")

    zc = 0.044

    # 1. Sand-cast UCP205 housing arch + slotted mounting feet (z = 0.000 .. 0.082)
    bm_house = _make_annular_extrude_y(0.038, 0.025, -0.018, 0.018, zc, segs=56)
    # Wide mounting baseplate
    _add_box_bm(bm_house, (0.142, 0.040, 0.015), (0.0, 0.0, 0.0075))
    # Arch legs & side gussets joining barrel to baseplate
    _add_box_bm(bm_house, (0.072, 0.032, 0.038), (0.0, 0.0, 0.026))
    for sx in (-0.042, 0.042):
        _add_box_bm(bm_house, (0.018, 0.022, 0.028), (sx, 0.0, 0.022))
    # Top boss pad for grease fitting
    _add_cylinder_bm(bm_house, 0.009, zc + 0.035, zc + 0.041, segs=24)
    m_house = _recalc_and_uv(bm_house, uv_scale=16.0)
    m_house.name = "k009_housing_mesh"
    obj_house = bpy.data.objects.new("k009_housing", m_house)
    bpy.context.collection.objects.link(obj_house)
    obj_house.data.materials.append(mat_iron)

    # 2. Brass Zerk grease nipple at apex
    bm_zerk = bmesh.new()
    _add_cylinder_bm(bm_zerk, 0.0045, zc + 0.040, zc + 0.045, segs=6)
    _add_cylinder_bm(bm_zerk, 0.0028, zc + 0.0445, zc + 0.050, segs=16)
    m_zerk = _recalc_and_uv(bm_zerk, uv_scale=36.0)
    m_zerk.name = "k009_grease_fitting_mesh"
    obj_zerk = bpy.data.objects.new("k009_grease_fitting", m_zerk)
    bpy.context.collection.objects.link(obj_zerk)
    obj_zerk.data.materials.append(mat_brass)

    # 3. Pressed bearing outer race insert + 2 hold-down flange bolts
    bm_race = _make_annular_extrude_y(0.0252, 0.016, -0.016, 0.016, zc, segs=48)
    m_race = _recalc_and_uv(bm_race, uv_scale=28.0)
    m_race.name = "k009_bearing_insert_mesh"
    obj_race = bpy.data.objects.new("k009_bearing_insert", m_race)
    bpy.context.collection.objects.link(obj_race)
    obj_race.data.materials.append(mat_steel)

    bm_bolts = bmesh.new()
    for sx in (-0.056, 0.056):
        _add_cylinder_bm(bm_bolts, 0.0065, 0.0145, 0.023, segs=6, center=(sx, 0.0))
        _add_cylinder_bm(bm_bolts, 0.0095, 0.014, 0.0165, segs=24, center=(sx, 0.0))
    m_bolts = _recalc_and_uv(bm_bolts, uv_scale=30.0)
    m_bolts.name = "k009_mount_bolts_mesh"
    obj_bolts = bpy.data.objects.new("k009_mount_bolts", m_bolts)
    bpy.context.collection.objects.link(obj_bolts)
    obj_bolts.data.materials.append(mat_oxide)

    # 4. Rotating stepped shaft stub + locking collar around Y axis (at z = zc)
    bm_sh = bmesh.new()
    bmesh.ops.create_cone(bm_sh, cap_ends=True, cap_tris=False, segments=40, radius1=0.0125, radius2=0.0125, depth=0.096)
    bmesh.ops.create_cone(bm_sh, cap_ends=True, cap_tris=False, segments=40, radius1=0.0165, radius2=0.0165, depth=0.044)
    bmesh.ops.rotate(bm_sh, verts=bm_sh.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "X"))
    m_sh = _recalc_and_uv(bm_sh, uv_scale=26.0)
    m_sh.name = "k009_shaft_stub_mesh"
    obj_sh = bpy.data.objects.new("k009_shaft_stub", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.location = (0.0, 0.0, zc)
    obj_sh.data.materials.append(mat_chrome)

    _add_spin_keyframes(obj_sh, axis_idx=1, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
