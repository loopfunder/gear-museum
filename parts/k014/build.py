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


def _involute_ring_pts(z_teeth, module_m, alpha_deg=20.0, steps=3, phase=0.0):
    alpha = math.radians(alpha_deg)
    rp = 0.5 * module_m * z_teeth
    rb = rp * math.cos(alpha)
    ra = rp + module_m
    rf = max(0.002, rp - 1.2 * module_m)
    inv_a = math.tan(alpha) - alpha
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
        center = phase + 2.0 * math.pi * k / z_teeth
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


def _make_worm_wheel_loft(outer_pts, r_inner, z0, z1, lead_angle, total_twist, slices=6):
    bm = bmesh.new()
    rings_out, rings_in = [], []
    z_mid = 0.5 * (z0 + z1)
    for s in range(slices + 1):
        t = s / slices
        z = z0 + (z1 - z0) * t
        ang = total_twist * (t - 0.5)
        # Concave throat pinch toward midplane
        throat = 1.0 - 0.045 * (1.0 - (2.0 * t - 1.0) ** 2)
        ca, sa = math.cos(ang), math.sin(ang)
        r_out, r_in = [], []
        for x, y in outer_pts:
            xr, yr = (x * ca - y * sa) * throat, (x * sa + y * ca) * throat
            r_out.append(bm.verts.new((xr, yr, z)))
            ai = math.atan2(y, x) + ang
            r_in.append(bm.verts.new((r_inner * math.cos(ai), r_inner * math.sin(ai), z)))
        rings_out.append(r_out)
        rings_in.append(r_in)

    n = len(outer_pts)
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


def _make_two_start_worm_x(x0, x1, r_root, r_tip, n_wraps=3.5, segs_per_turn=24):
    """Build a continuous 2-start helical worm screw along X."""
    bm = bmesh.new()
    # Profile of a 2-lobed trapezoidal cross-section rotated along X
    n_prof = 24
    prof_pts = []
    for i in range(n_prof):
        a = 2.0 * math.pi * i / n_prof
        # 2-start symmetry: cos(2*a) modulates radius cleanly into two helical lands
        w = max(-1.0, min(1.0, 2.2 * math.cos(2.0 * a)))
        r = r_root + 0.5 * (w + 1.0) * (r_tip - r_root)
        prof_pts.append((r * math.cos(a), r * math.sin(a)))

    slices = int(round(n_wraps * segs_per_turn))
    rings = []
    for s in range(slices + 1):
        t = s / slices
        x = x0 + (x1 - x0) * t
        ang = 2.0 * math.pi * n_wraps * t
        ca, sa = math.cos(ang), math.sin(ang)
        rings.append([bm.verts.new((x, y * ca - z * sa, y * sa + z * ca)) for y, z in prof_pts])

    for s in range(slices):
        for i in range(n_prof):
            j = (i + 1) % n_prof
            bm.faces.new((rings[s][i], rings[s][j], rings[s + 1][j], rings[s + 1][i]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[slices])
    return bm


def _add_cylinder_bm(bm, radius, z0, z1, segs=40, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=z1 - z0, matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _add_cylinder_x(bm, radius, x0, x1, segs=36, center_yz=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=x1 - x0,
        matrix=Matrix.Translation((0.5 * (x0 + x1), center_yz[0], center_yz[1])) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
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


def _add_spin_keyframes(obj, axis_idx, turns, frame_start=1, frame_end=61, steps=48):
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
    mat_bronze = load_material("phosphor_bronze")
    mat_chrome = load_material("hardened_chrome")
    mat_oxide = load_material("oxide_black_steel")

    z_wheel = 0.036
    y_worm = -0.052  # wheel rp=0.040 + worm rp=0.012 = 0.052m center distance

    # 1. Grounded cast-iron open gearbox saddle (z = 0.000 .. 0.058)
    bm_sad = bmesh.new()
    _add_box_bm(bm_sad, (0.140, 0.130, 0.012), (0.0, -0.015, 0.006))
    # Central spindle tower for vertical worm wheel
    _add_cylinder_bm(bm_sad, 0.022, 0.010, 0.024, segs=40, center=(0.0, 0.0))
    # Twin worm bearing stanchion towers at x = +-0.054, y = y_worm
    for sx in (-0.054, 0.054):
        _add_box_bm(bm_sad, (0.016, 0.032, z_wheel - 0.004), (sx, y_worm, 0.5 * (z_wheel - 0.004) + 0.008))
        _add_cylinder_x(bm_sad, 0.015, sx - 0.008, sx + 0.008, segs=36, center_yz=(y_worm, z_wheel))
    m_sad = _recalc_and_uv(bm_sad, uv_scale=14.0)
    m_sad.name = "k014_gearbox_saddle_mesh"
    obj_sad = bpy.data.objects.new("k014_gearbox_saddle", m_sad)
    bpy.context.collection.objects.link(obj_sad)
    obj_sad.data.materials.append(mat_iron)

    # 2. Stationary grounded vertical wheel spindle + 4 corner bolts
    bm_sp = bmesh.new()
    _add_cylinder_bm(bm_sp, 0.010, 0.010, 0.056, segs=36, center=(0.0, 0.0))
    m_sp = _recalc_and_uv(bm_sp, uv_scale=28.0)
    m_sp.name = "k014_wheel_spindle_mesh"
    obj_sp = bpy.data.objects.new("k014_wheel_spindle", m_sp)
    bpy.context.collection.objects.link(obj_sp)
    obj_sp.data.materials.append(mat_chrome)

    bm_hw = bmesh.new()
    for sx in (-0.056, 0.056):
        for sy in (-0.068, 0.038):
            _add_cylinder_bm(bm_hw, 0.005, 0.0115, 0.0175, segs=6, center=(sx, sy))
    m_hw = _recalc_and_uv(bm_hw, uv_scale=30.0)
    m_hw.name = "k014_mount_bolts_mesh"
    obj_hw = bpy.data.objects.new("k014_mount_bolts", m_hw)
    bpy.context.collection.objects.link(obj_hw)
    obj_hw.data.materials.append(mat_oxide)

    # 3. Rotating 24T concave-throated phosphor bronze worm wheel (centered at (0, 0, z_wheel))
    wheel_out, rp = _involute_ring_pts(24, 0.040 / 12.0, alpha_deg=20.0, steps=3, phase=0.0)
    bm_wh = _make_worm_wheel_loft(wheel_out, 0.028, z_wheel - 0.010, z_wheel + 0.010, 0.18, 0.16, slices=6)
    n_w = 56
    w_out = [(0.029 * math.cos(2 * math.pi * i / n_w), 0.029 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    w_in = [(0.0101 * math.cos(2 * math.pi * i / n_w), 0.0101 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    _merge_bm(bm_wh, _make_annular_extrude(w_out, w_in, z_wheel - 0.006, z_wheel + 0.006))
    h_out = [(0.019 * math.cos(2 * math.pi * i / n_w), 0.019 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    h_in = [(0.0101 * math.cos(2 * math.pi * i / n_w), 0.0101 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    _merge_bm(bm_wh, _make_annular_extrude(h_out, h_in, 0.022, 0.052, bevel=0.0005))

    m_wh = _recalc_and_uv(bm_wh, uv_scale=26.0)
    m_wh.name = "k014_worm_wheel_mesh"
    obj_wh = bpy.data.objects.new("k014_worm_wheel", m_wh)
    bpy.context.collection.objects.link(obj_wh)
    obj_wh.data.materials.append(mat_bronze)

    # 4. Rotating 2-start hardened chrome helical worm along X at (0, y_worm, z_wheel)
    bm_wm = _make_two_start_worm_x(-0.032, 0.032, 0.009, 0.0145, n_wraps=3.5, segs_per_turn=24)
    _add_cylinder_x(bm_wm, 0.0085, -0.072, -0.031, segs=32, center_yz=(0.0, 0.0))
    _add_cylinder_x(bm_wm, 0.0085, 0.031, 0.072, segs=32, center_yz=(0.0, 0.0))
    m_wm = _recalc_and_uv(bm_wm, uv_scale=28.0)
    m_wm.name = "k014_worm_screw_mesh"
    obj_wm = bpy.data.objects.new("k014_worm_screw", m_wm)
    bpy.context.collection.objects.link(obj_wm)
    obj_wm.location = (0.0, y_worm, z_wheel)
    obj_wm.data.materials.append(mat_chrome)

    # 12:1 exact reduction animation (2-start worm : 24T wheel)
    _add_spin_keyframes(obj_wm, axis_idx=0, turns=12.0, frame_start=1, frame_end=61, steps=48)
    _add_spin_keyframes(obj_wh, axis_idx=2, turns=-1.0, frame_start=1, frame_end=61, steps=16)
    scene.frame_set(1)
