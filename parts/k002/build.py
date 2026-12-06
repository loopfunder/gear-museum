import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=10.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


def _make_annular_extrude(outer_pts, inner_pts, z0, z1, bevel=0.0):
    bm = bmesh.new()
    n = len(outer_pts)
    v_bo = [bm.verts.new((x, y, z0)) for x, y in outer_pts]
    v_bi = [bm.verts.new((x, y, z0)) for x, y in inner_pts]
    v_to = [bm.verts.new((x, y, z1)) for x, y in outer_pts]
    v_ti = [bm.verts.new((x, y, z1)) for x, y in inner_pts]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_bo[i], v_bo[j], v_to[j], v_to[i]))
        bm.faces.new((v_bi[j], v_bi[i], v_ti[i], v_ti[j]))
        bm.faces.new((v_to[i], v_to[j], v_ti[j], v_ti[i]))
        bm.faces.new((v_bo[j], v_bo[i], v_bi[i], v_bi[j]))
    if bevel > 0.0:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        edges = [e for e in bm.edges if all(abs(v.co.z - z1) < 1e-6 for v in e.verts)]
        edges += [e for e in bm.edges if all(abs(v.co.z - z0) < 1e-6 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES")
    return bm


def _involute_shifted_pts(z_teeth, module_m, alpha_deg=20.0, profile_shift=0.35, steps=5):
    alpha = math.radians(alpha_deg)
    rp = 0.5 * module_m * z_teeth
    rb = rp * math.cos(alpha)
    ra = rp + module_m * (1.0 + profile_shift)
    rf = max(0.004, rp - module_m * (1.25 - profile_shift))
    inv_a = math.tan(alpha) - alpha
    half_tooth_p = (math.pi * 0.5 + 2.0 * profile_shift * math.tan(alpha)) / z_teeth

    def flank_angle(r):
        if r <= rb:
            return half_tooth_p + inv_a
        c = max(-1.0, min(1.0, rb / r))
        phi = math.acos(c)
        return half_tooth_p + inv_a - (math.tan(phi) - phi)

    pts = []
    r_start = max(rb, rf)
    for k in range(z_teeth):
        center = 2.0 * math.pi * k / z_teeth
        a0 = center - flank_angle(r_start) - 0.14 * (2.0 * math.pi / z_teeth)
        pts.append((rf * math.cos(a0), rf * math.sin(a0)))
        if rf < rb:
            a_rb = center - flank_angle(rb)
            pts.append((rf * math.cos(a_rb), rf * math.sin(a_rb)))
        for s in range(steps + 1):
            r = r_start + (ra - r_start) * (s / steps)
            ang = center - flank_angle(r)
            pts.append((r * math.cos(ang), r * math.sin(ang)))
        for s in range(steps, -1, -1):
            r = r_start + (ra - r_start) * (s / steps)
            ang = center + flank_angle(r)
            pts.append((r * math.cos(ang), r * math.sin(ang)))
        if rf < rb:
            a_rb2 = center + flank_angle(rb)
            pts.append((rf * math.cos(a_rb2), rf * math.sin(a_rb2)))
        a1 = center + flank_angle(r_start) + 0.14 * (2.0 * math.pi / z_teeth)
        pts.append((rf * math.cos(a1), rf * math.sin(a1)))
    return pts


def _spline_ring_pts(n_splines, r_outer, r_root):
    pts = []
    for i in range(n_splines):
        a0 = 2.0 * math.pi * i / n_splines
        da = 2.0 * math.pi / (4.0 * n_splines)
        for a, r in ((a0 - da, r_root), (a0 - 0.45 * da, r_outer), (a0 + 0.45 * da, r_outer), (a0 + da, r_root)):
            pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def _add_cylinder_bm(bm, radius, z0, z1, segs=48):
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=z1 - z0,
        matrix=Matrix.Translation((0.0, 0.0, 0.5 * (z0 + z1))),
    )


def _add_spin_keyframes(obj, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=8):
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

    mat_chrome = load_material("hardened_chrome")
    mat_oxide = load_material("oxide_black_steel")
    mat_bronze = load_material("phosphor_bronze")

    # 1. Grounded stationary mounting pedestal collar (z = 0.000 .. 0.005)
    n_col = 48
    out_c = [(0.022 * math.cos(2 * math.pi * i / n_col), 0.022 * math.sin(2 * math.pi * i / n_col)) for i in range(n_col)]
    in_c = [(0.0078 * math.cos(2 * math.pi * i / n_col), 0.0078 * math.sin(2 * math.pi * i / n_col)) for i in range(n_col)]
    bm_col = _make_annular_extrude(out_c, in_c, 0.0, 0.005, bevel=0.0005)
    m_col = _recalc_and_uv(bm_col, uv_scale=28.0)
    m_col.name = "k002_thrust_collar_mesh"
    obj_col = bpy.data.objects.new("k002_thrust_collar", m_col)
    bpy.context.collection.objects.link(obj_col)
    obj_col.data.materials.append(mat_bronze)

    # 2. Stationary grounded chrome shaft mandrel (z = 0.000 .. 0.056)
    bm_pin = bmesh.new()
    _add_cylinder_bm(bm_pin, 0.008, 0.0, 0.056, segs=40)
    _add_cylinder_bm(bm_pin, 0.014, 0.0, 0.003, segs=40)
    m_pin = _recalc_and_uv(bm_pin, uv_scale=28.0)
    m_pin.name = "k002_shaft_mandrel_mesh"
    obj_pin = bpy.data.objects.new("k002_shaft_mandrel", m_pin)
    bpy.context.collection.objects.link(obj_pin)
    obj_pin.data.materials.append(mat_chrome)

    # 3. Rotating 12T profile-shifted involute pinion (z = 0.0045 .. 0.036)
    outer_pts = _involute_shifted_pts(12, 0.004, alpha_deg=20.0, profile_shift=0.35, steps=5)
    inner_pts = [(0.0081 * math.cos(a), 0.0081 * math.sin(a)) for a in (math.atan2(y, x) for x, y in outer_pts)]
    bm_pinion = _make_annular_extrude(outer_pts, inner_pts, 0.008, 0.034)

    # Integral lower shoulder collar (z = 0.0045 .. 0.0085)
    n_s = 48
    s_out = [(0.0175 * math.cos(2 * math.pi * i / n_s), 0.0175 * math.sin(2 * math.pi * i / n_s)) for i in range(n_s)]
    s_in = [(0.0081 * math.cos(2 * math.pi * i / n_s), 0.0081 * math.sin(2 * math.pi * i / n_s)) for i in range(n_s)]
    bm_sh = _make_annular_extrude(s_out, s_in, 0.0045, 0.0085, bevel=0.0005)
    me_sh = bpy.data.meshes.new("_sh")
    bm_sh.to_mesh(me_sh)
    bm_sh.free()
    bm_pinion.from_mesh(me_sh)
    bpy.data.meshes.remove(me_sh)

    m_pinion = _recalc_and_uv(bm_pinion, uv_scale=32.0)
    m_pinion.name = "k002_pinion_gear_mesh"
    obj_pinion = bpy.data.objects.new("k002_pinion_gear", m_pinion)
    bpy.context.collection.objects.link(obj_pinion)
    obj_pinion.data.materials.append(mat_chrome)

    # 4. Integral splined upper drive collar (z = 0.0335 .. 0.050, parented to pinion)
    spl_out = _spline_ring_pts(10, 0.0165, 0.0140)
    n_sp = len(spl_out)
    spl_in = [(0.0081 * math.cos(2 * math.pi * i / n_sp), 0.0081 * math.sin(2 * math.pi * i / n_sp)) for i in range(n_sp)]
    bm_spl = _make_annular_extrude(spl_out, spl_in, 0.0335, 0.050, bevel=0.0004)
    m_spl = _recalc_and_uv(bm_spl, uv_scale=30.0)
    m_spl.name = "k002_splined_collar_mesh"
    obj_spl = bpy.data.objects.new("k002_splined_collar", m_spl)
    bpy.context.collection.objects.link(obj_spl)
    obj_spl.parent = obj_pinion
    obj_spl.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_pinion, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
