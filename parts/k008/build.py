import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=30.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


def _revolve_profile(profile_rz, segs=64):
    """Revolve a closed 2D (r, z) polygon around the Z axis."""
    bm = bmesh.new()
    m = len(profile_rz)
    rings = []
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((r * ca, r * sa, z)) for r, z in profile_rz])
    for s in range(segs):
        ns = (s + 1) % segs
        for i in range(m):
            ni = (i + 1) % m
            bm.faces.new((rings[s][i], rings[ns][i], rings[ns][ni], rings[s][ni]))
    return bm


def _add_cylinder_bm(bm, radius, z0, z1, segs=40, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=z1 - z0, matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _add_spin_keyframes(obj, axis_idx, turns, frame_start=1, frame_end=61, steps=16):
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

    mat_dark = load_material("anodized_aluminum_dark")
    mat_chrome = load_material("hardened_chrome")
    mat_ceramic = load_material("ceramic_bearing_white")
    mat_brass = load_material("brushed_brass")

    z_mid = 0.011
    r_pitch = 0.0305
    r_ball = 0.0061

    # 1. Grounded dark anodized flanged inspection housing + base disc (z = 0.000 .. 0.020)
    prof_seat = [
        (0.0195, 0.000), (0.048, 0.000), (0.048, 0.005), (0.044, 0.005),
        (0.044, 0.018), (0.0398, 0.018), (0.0398, 0.003), (0.0195, 0.003),
    ]
    bm_seat = _revolve_profile(prof_seat, segs=64)
    m_seat = _recalc_and_uv(bm_seat, uv_scale=24.0)
    m_seat.name = "k008_mounting_seat_mesh"
    obj_seat = bpy.data.objects.new("k008_mounting_seat", m_seat)
    bpy.context.collection.objects.link(obj_seat)
    obj_seat.data.materials.append(mat_dark)

    # 2. Grounded stationary central chrome shaft stub (z = 0.000 .. 0.025)
    bm_stub = bmesh.new()
    _add_cylinder_bm(bm_stub, 0.0201, 0.0, 0.025, segs=56)
    m_stub = _recalc_and_uv(bm_stub, uv_scale=28.0)
    m_stub.name = "k008_center_stub_mesh"
    obj_stub = bpy.data.objects.new("k008_center_stub", m_stub)
    bpy.context.collection.objects.link(obj_stub)
    obj_stub.data.materials.append(mat_chrome)

    # 3. Stationary grooved outer race (seated flush inside mounting seat, z = 0.002 .. 0.020)
    # Concave raceway groove at r = 0.0365m so balls (0.0305 + 0.0061 = 0.0366m) seat with 0.1mm contact
    prof_outer = [
        (0.0350, 0.002), (0.0400, 0.002), (0.0400, 0.020), (0.0350, 0.020),
        (0.0350, 0.016), (0.0364, 0.0135), (0.0365, 0.011), (0.0364, 0.0085), (0.0350, 0.006),
    ]
    bm_outer = _revolve_profile(prof_outer, segs=64)
    m_outer = _recalc_and_uv(bm_outer, uv_scale=30.0)
    m_outer.name = "k008_outer_race_mesh"
    obj_outer = bpy.data.objects.new("k008_outer_race", m_outer)
    bpy.context.collection.objects.link(obj_outer)
    obj_outer.data.materials.append(mat_chrome)

    # 4. Rotating grooved inner race (z = 0.002 .. 0.020)
    prof_inner = [
        (0.0200, 0.002), (0.0260, 0.002), (0.0260, 0.006),
        (0.0246, 0.0085), (0.0245, 0.011), (0.0246, 0.0135),
        (0.0260, 0.016), (0.0260, 0.020), (0.0200, 0.020),
    ]
    bm_inner = _revolve_profile(prof_inner, segs=64)
    m_inner = _recalc_and_uv(bm_inner, uv_scale=30.0)
    m_inner.name = "k008_inner_race_mesh"
    obj_inner = bpy.data.objects.new("k008_inner_race", m_inner)
    bpy.context.collection.objects.link(obj_inner)
    obj_inner.data.materials.append(mat_chrome)

    # 5. Stamped brushed-brass ribbon retainer cage (rotating at half inner-race speed)
    prof_cage = [
        (0.0288, 0.0065), (0.0322, 0.0065), (0.0322, 0.0155), (0.0288, 0.0155),
    ]
    bm_cage = _revolve_profile(prof_cage, segs=54)
    m_cage = _recalc_and_uv(bm_cage, uv_scale=32.0)
    m_cage.name = "k008_retainer_cage_mesh"
    obj_cage = bpy.data.objects.new("k008_retainer_cage", m_cage)
    bpy.context.collection.objects.link(obj_cage)
    obj_cage.data.materials.append(mat_brass)

    # 6. 9 precision white ceramic balls seated cleanly inside raceway grooves + cage
    bm_balls = bmesh.new()
    for k in range(9):
        ang = 2.0 * math.pi * k / 9.0
        bmesh.ops.create_uvsphere(
            bm_balls, u_segments=20, v_segments=12, radius=r_ball,
            matrix=Matrix.Translation((r_pitch * math.cos(ang), r_pitch * math.sin(ang), z_mid)),
        )
    m_balls = _recalc_and_uv(bm_balls, uv_scale=36.0)
    m_balls.name = "k008_ceramic_balls_mesh"
    obj_balls = bpy.data.objects.new("k008_ceramic_balls", m_balls)
    bpy.context.collection.objects.link(obj_balls)
    obj_balls.parent = obj_cage
    obj_balls.data.materials.append(mat_ceramic)

    _add_spin_keyframes(obj_inner, axis_idx=2, turns=2.0, frame_start=1, frame_end=61, steps=16)
    _add_spin_keyframes(obj_cage, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=16)
    scene.frame_set(1)
