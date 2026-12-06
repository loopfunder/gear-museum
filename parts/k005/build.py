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


def _involute_ring_pts(z_teeth, module_t, alpha_t, cos_beta, steps=3):
    rp = 0.5 * module_t * z_teeth
    rb = rp * math.cos(alpha_t)
    ra = rp + module_t * cos_beta
    rf = max(0.002, rp - 1.25 * module_t * cos_beta)
    inv_a = math.tan(alpha_t) - alpha_t
    half_tooth_p = math.pi / (2.0 * z_teeth)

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
    return pts, rp


def _make_helical_loft(outer_pts, r_inner, z0, z1, twist_start, twist_end, slices=6):
    bm = bmesh.new()
    n = len(outer_pts)
    rings_out = []
    rings_in = []
    for s in range(slices + 1):
        t = s / slices
        z = z0 + (z1 - z0) * t
        ang = twist_start + (twist_end - twist_start) * t
        ca, sa = math.cos(ang), math.sin(ang)
        r_out = []
        r_in = []
        for i, (x, y) in enumerate(outer_pts):
            r_out.append(bm.verts.new((x * ca - y * sa, x * sa + y * ca, z)))
            ai = math.atan2(y, x) + ang
            r_in.append(bm.verts.new((r_inner * math.cos(ai), r_inner * math.sin(ai), z)))
        rings_out.append(r_out)
        rings_in.append(r_in)

    for s in range(slices):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((rings_out[s][i], rings_out[s][j], rings_out[s + 1][j], rings_out[s + 1][i]))
            bm.faces.new((rings_in[s][j], rings_in[s][i], rings_in[s + 1][i], rings_in[s + 1][j]))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((rings_out[slices][i], rings_out[slices][j], rings_in[slices][j], rings_in[slices][i]))
        bm.faces.new((rings_out[0][j], rings_out[0][i], rings_in[0][i], rings_in[0][j]))
    return bm


def _add_cylinder_bm(bm, radius, z0, z1, segs=48, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=z1 - z0, matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _merge_bm(dst, src):
    me = bpy.data.meshes.new("_tmp_m")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)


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

    mat_steel = load_material("machined_steel")
    mat_oxide = load_material("oxide_black_steel")
    mat_bronze = load_material("phosphor_bronze")
    mat_chrome = load_material("hardened_chrome")

    beta = math.radians(20.0)
    mn = 0.004
    mt = mn / math.cos(beta)
    alpha_t = math.atan(math.tan(math.radians(20.0)) / math.cos(beta))

    # 1. Grounded bronze thrust ring (z = 0.000 .. 0.005)
    n_c = 56
    c_out = [(0.028 * math.cos(2 * math.pi * i / n_c), 0.028 * math.sin(2 * math.pi * i / n_c)) for i in range(n_c)]
    c_in = [(0.0118 * math.cos(2 * math.pi * i / n_c), 0.0118 * math.sin(2 * math.pi * i / n_c)) for i in range(n_c)]
    bm_col = _make_annular_extrude(c_out, c_in, 0.0, 0.005, bevel=0.0005)
    m_col = _recalc_and_uv(bm_col, uv_scale=28.0)
    m_col.name = "k005_thrust_collar_mesh"
    obj_col = bpy.data.objects.new("k005_thrust_collar", m_col)
    bpy.context.collection.objects.link(obj_col)
    obj_col.data.materials.append(mat_bronze)

    # 2. Grounded stationary chrome mandrel (z = 0.000 .. 0.052)
    bm_pin = bmesh.new()
    _add_cylinder_bm(bm_pin, 0.012, 0.0, 0.052, segs=48)
    _add_cylinder_bm(bm_pin, 0.018, 0.0, 0.003, segs=48)
    m_pin = _recalc_and_uv(bm_pin, uv_scale=28.0)
    m_pin.name = "k005_center_mandrel_mesh"
    obj_pin = bpy.data.objects.new("k005_center_mandrel", m_pin)
    bpy.context.collection.objects.link(obj_pin)
    obj_pin.data.materials.append(mat_chrome)

    # 3. Rotating 24T Herringbone gear body
    outer_pts, rp = _involute_ring_pts(24, mt, alpha_t, math.cos(beta), steps=3)
    half_w = 0.016
    twist = (half_w * math.tan(beta)) / rp
    # Lower helix (+beta): z = 0.006 .. 0.022
    bm_gear = _make_helical_loft(outer_pts, 0.036, 0.006, 0.022, 0.0, twist, slices=6)
    # Central relief groove drum (z = 0.0215 .. 0.0265)
    n_w = 64
    g_out = [(0.045 * math.cos(2 * math.pi * i / n_w), 0.045 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    g_in = [(0.020 * math.cos(2 * math.pi * i / n_w), 0.020 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    _merge_bm(bm_gear, _make_annular_extrude(g_out, g_in, 0.0215, 0.0265))
    # Upper helix (-beta): z = 0.026 .. 0.042
    _merge_bm(bm_gear, _make_helical_loft(outer_pts, 0.036, 0.026, 0.042, twist, 0.0, slices=6))

    # Recessed web + heavy flanged hub
    w_out = [(0.0372 * math.cos(2 * math.pi * i / n_w), 0.0372 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    w_in = [(0.022 * math.cos(2 * math.pi * i / n_w), 0.022 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    _merge_bm(bm_gear, _make_annular_extrude(w_out, w_in, 0.014, 0.034))

    h_out = [(0.024 * math.cos(2 * math.pi * i / n_w), 0.024 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    h_in = [(0.0121 * math.cos(2 * math.pi * i / n_w), 0.0121 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    _merge_bm(bm_gear, _make_annular_extrude(h_out, h_in, 0.0045, 0.046, bevel=0.0006))

    m_gear = _recalc_and_uv(bm_gear, uv_scale=32.0)
    m_gear.name = "k005_herringbone_gear_mesh"
    obj_gear = bpy.data.objects.new("k005_herringbone_gear", m_gear)
    bpy.context.collection.objects.link(obj_gear)
    obj_gear.data.materials.append(mat_steel)

    # 4. 6 Hub flange cap bolts (parented to rotating gear)
    bm_bolts = bmesh.new()
    for s in range(6):
        ang = s * math.pi / 3.0
        _add_cylinder_bm(bm_bolts, 0.0032, 0.0335, 0.041, segs=6, center=(0.029 * math.cos(ang), 0.029 * math.sin(ang)))
    m_bolts = _recalc_and_uv(bm_bolts, uv_scale=32.0)
    m_bolts.name = "k005_hub_bolts_mesh"
    obj_bolts = bpy.data.objects.new("k005_hub_bolts", m_bolts)
    bpy.context.collection.objects.link(obj_bolts)
    obj_bolts.parent = obj_gear
    obj_bolts.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_gear, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
