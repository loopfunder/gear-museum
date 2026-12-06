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


def _revolve_profile_x(profile_xr, segs=48):
    bm = bmesh.new()
    m = len(profile_xr)
    rings = []
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((x, r * ca, r * sa)) for x, r in profile_xr])
    for s in range(segs):
        ns = (s + 1) % segs
        for i in range(m - 1):
            bm.faces.new((rings[s][i], rings[s][i + 1], rings[ns][i + 1], rings[ns][i]))
    bm.faces.new([rings[s][0] for s in range(segs - 1, -1, -1)])
    bm.faces.new([rings[s][m - 1] for s in range(segs)])
    return bm


def _add_spline_section_x(bm, x0, x1, n_splines, r_outer, r_root):
    pts = []
    for i in range(n_splines):
        a0 = 2.0 * math.pi * i / n_splines
        da = 2.0 * math.pi / (4.0 * n_splines)
        for a, r in ((a0 - da, r_root), (a0 - 0.45 * da, r_outer), (a0 + 0.45 * da, r_outer), (a0 + da, r_root)):
            pts.append((r * math.cos(a), r * math.sin(a)))
    n = len(pts)
    v0 = [bm.verts.new((x0, y, z)) for y, z in pts]
    v1 = [bm.verts.new((x1, y, z)) for y, z in pts]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bm.faces.new(v0[::-1])
    bm.faces.new(v1)


def _make_v_cradle_bm(cx, z_axis, r_journal):
    """Build a solid V-block inspection cradle whose V-faces touch a cylinder of r_journal at z_axis."""
    bm = bmesh.new()
    # V-notch at 45 deg: tangency height z_t = z_axis - r_journal * cos(45) = z_axis - 0.7071*r_journal
    w = 0.032
    y_half = 0.028
    # Apex of V-groove sits slightly below shaft bottom so angled flanks kiss the journal cleanly
    z_apex = z_axis - r_journal * math.sqrt(2.0)
    z_top = z_axis - 0.002
    dy_top = z_top - z_apex
    pts = [
        (-y_half, 0.0), (y_half, 0.0), (y_half, z_top),
        (dy_top, z_top), (0.0, z_apex), (-dy_top, z_top), (-y_half, z_top),
    ]
    v_f = [bm.verts.new((cx - w * 0.5, y, z)) for y, z in pts]
    v_b = [bm.verts.new((cx + w * 0.5, y, z)) for y, z in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_f[i], v_f[j], v_b[j], v_b[i]))
    bm.faces.new(v_f[::-1])
    bm.faces.new(v_b)
    return bm


def _merge_bm(dst, src):
    me = bpy.data.meshes.new("_m")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)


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

    mat_cobalt = load_material("anodized_aluminum_cobalt")
    mat_chrome = load_material("hardened_chrome")
    mat_oxide = load_material("oxide_black_steel")
    mat_iron = load_material("cast_iron_housing")

    z_axis = 0.044
    r_journal = 0.014

    # 1. Grounded cast-iron datum base rail connecting twin V-block cradles (z = 0.000 .. 0.010)
    bm_rail = bmesh.new()
    bmesh.ops.create_cube(
        bm_rail, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 0.005)) @ Matrix.Diagonal((0.200, 0.072, 0.010, 1.0)),
    )
    m_rail = _recalc_and_uv(bm_rail, uv_scale=14.0)
    m_rail.name = "k010_datum_rail_mesh"
    obj_rail = bpy.data.objects.new("k010_datum_rail", m_rail)
    bpy.context.collection.objects.link(obj_rail)
    obj_rail.data.materials.append(mat_iron)

    # 2. Twin cobalt anodized V-block inspection cradles seated on datum rail
    bm_v = _make_v_cradle_bm(-0.072, z_axis, r_journal)
    _merge_bm(bm_v, _make_v_cradle_bm(0.072, z_axis, r_journal))
    m_v = _recalc_and_uv(bm_v, uv_scale=20.0)
    m_v.name = "k010_v_cradles_mesh"
    obj_v = bpy.data.objects.new("k010_v_cradles", m_v)
    bpy.context.collection.objects.link(obj_v)
    obj_v.data.materials.append(mat_cobalt)

    # 3. Rotating stepped chrome drive shaft (length 0.240m along X, journals at +-0.072)
    prof = [
        (-0.120, 0.010), (-0.118, 0.012), (-0.095, 0.012), (-0.095, 0.014),
        (-0.042, 0.014), (-0.040, 0.021), (-0.002, 0.021), (-0.002, 0.018),
        (0.002, 0.018), (0.002, 0.021), (0.032, 0.021), (0.034, 0.014),
        (0.092, 0.014), (0.092, 0.0115), (0.118, 0.0115), (0.120, 0.010),
    ]
    bm_sh = _revolve_profile_x(prof, segs=48)
    _add_spline_section_x(bm_sh, -0.040, -0.004, 16, 0.0222, 0.0195)
    # Raised DIN key feather on central journal
    bmesh.ops.create_cube(
        bm_sh, size=1.0,
        matrix=Matrix.Translation((0.017, 0.0, 0.0215)) @ Matrix.Diagonal((0.022, 0.0055, 0.0035, 1.0)),
    )
    m_sh = _recalc_and_uv(bm_sh, uv_scale=26.0)
    m_sh.name = "k010_drive_shaft_mesh"
    obj_sh = bpy.data.objects.new("k010_drive_shaft", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.location = (0.0, 0.0, z_axis)
    obj_sh.data.materials.append(mat_chrome)

    # 4. Oxide-black clamping locknut collar on shaft end (parented to shaft)
    bm_nut = bmesh.new()
    bmesh.ops.create_cone(
        bm_nut, cap_ends=True, cap_tris=False, segments=6, radius1=0.017, radius2=0.017, depth=0.014,
        matrix=Matrix.Translation((0.106, 0.0, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
    )
    m_nut = _recalc_and_uv(bm_nut, uv_scale=30.0)
    m_nut.name = "k010_locknut_mesh"
    obj_nut = bpy.data.objects.new("k010_locknut", m_nut)
    bpy.context.collection.objects.link(obj_nut)
    obj_nut.parent = obj_sh
    obj_nut.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_sh, axis_idx=0, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
