import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=28.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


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


def _make_bevel_gear_bm(z_teeth, module_m, pitch_angle, face_w, r_bore, phase=0.0):
    """Build a conical bevel gear whose cone apex sits at local origin (0,0,0), expanding along -Z."""
    outer_pts, rp = _involute_ring_pts(z_teeth, module_m, alpha_deg=20.0, steps=3, phase=phase)
    R = rp / math.sin(pitch_angle)
    s_inner = max(0.45, (R - face_w) / R)
    z_back = -R * math.cos(pitch_angle)
    z_front = z_back * s_inner

    bm = bmesh.new()
    n = len(outer_pts)
    inner_pts = [(r_bore * math.cos(a), r_bore * math.sin(a)) for a in (math.atan2(y, x) for x, y in outer_pts)]
    inner_front = [(r_bore * math.cos(a), r_bore * math.sin(a)) for a in (math.atan2(y, x) for x, y in outer_pts)]

    # Project tooth points onto spherical/conical back-cone taper
    back_out = []
    front_out = []
    for x, y in outer_pts:
        r_xy = math.hypot(x, y)
        dr = r_xy - rp
        bx = (rp + dr * math.cos(pitch_angle)) * (x / r_xy)
        by = (rp + dr * math.cos(pitch_angle)) * (y / r_xy)
        bz = z_back - dr * math.sin(pitch_angle)
        back_out.append(bm.verts.new((bx, by, bz)))
        front_out.append(bm.verts.new((bx * s_inner, by * s_inner, bz * s_inner)))

    back_in = [bm.verts.new((x, y, z_back - 0.004)) for x, y in inner_pts]
    front_in = [bm.verts.new((x, y, z_front + 0.002)) for x, y in inner_front]

    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((back_out[i], back_out[j], front_out[j], front_out[i]))
        bm.faces.new((back_in[j], back_in[i], front_in[i], front_in[j]))
        bm.faces.new((front_out[i], front_out[j], front_in[j], front_in[i]))
        bm.faces.new((back_out[j], back_out[i], back_in[i], back_in[j]))
    return bm, z_back


def _add_cylinder_bm(bm, radius, z0, z1, segs=40, center=(0.0, 0.0)):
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


def _add_spin_keyframes(obj, axis_idx, turns, base_rot=(0.0, 0.0, 0.0), frame_start=1, frame_end=61, steps=24):
    obj.rotation_mode = "XYZ"
    for i in range(steps + 1):
        t = i / steps
        frame = int(round(frame_start + t * (frame_end - frame_start)))
        rot = list(base_rot)
        rot[axis_idx] = base_rot[axis_idx] + 2.0 * math.pi * turns * t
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

    m = 0.0035
    z1, z2 = 16, 24
    delta1 = math.atan2(z1, z2)
    delta2 = math.atan2(z2, z1)
    apex_z = 0.068

    # 1. Grounded cast-iron L-frame gearbox bracket (z = 0.000 .. 0.092)
    bm_frame = bmesh.new()
    # Baseplate (z = 0 .. 0.014)
    _add_box_bm(bm_frame, (0.148, 0.110, 0.014), (-0.014, 0.0, 0.007))
    # Horizontal bearing tower at (0, 0)
    _add_cylinder_bm(bm_frame, 0.022, 0.012, 0.024, segs=40, center=(0.0, 0.0))
    # Vertical bearing stanchion at x = -0.064
    _add_box_bm(bm_frame, (0.020, 0.064, 0.080), (-0.064, 0.0, 0.052))
    # Horizontal stanchion boss centered at z = apex_z
    bm_boss = bmesh.new()
    _add_cylinder_bm(bm_boss, 0.020, -0.014, 0.014, segs=40)
    bmesh.ops.rotate(bm_boss, verts=bm_boss.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "Y"))
    bmesh.ops.translate(bm_boss, verts=bm_boss.verts, vec=(-0.064, 0.0, apex_z))
    _merge_bm(bm_frame, bm_boss)
    # Dual triangular gussets bracing vertical stanchion to baseplate
    for gy in (-0.026, 0.026):
        bm_g = bmesh.new()
        verts = [
            bm_g.verts.new((-0.055, gy - 0.005, 0.013)),
            bm_g.verts.new((-0.015, gy - 0.005, 0.013)),
            bm_g.verts.new((-0.055, gy - 0.005, 0.056)),
            bm_g.verts.new((-0.055, gy + 0.005, 0.013)),
            bm_g.verts.new((-0.015, gy + 0.005, 0.013)),
            bm_g.verts.new((-0.055, gy + 0.005, 0.056)),
        ]
        bm_g.faces.new((verts[0], verts[1], verts[2]))
        bm_g.faces.new((verts[5], verts[4], verts[3]))
        bm_g.faces.new((verts[0], verts[3], verts[4], verts[1]))
        bm_g.faces.new((verts[1], verts[4], verts[5], verts[2]))
        bm_g.faces.new((verts[2], verts[5], verts[3], verts[0]))
        _merge_bm(bm_frame, bm_g)
    m_frame = _recalc_and_uv(bm_frame, uv_scale=12.0)
    m_frame.name = "k006_gearbox_frame_mesh"
    obj_frame = bpy.data.objects.new("k006_gearbox_frame", m_frame)
    bpy.context.collection.objects.link(obj_frame)
    obj_frame.data.materials.append(mat_iron)

    # 2. Stationary shafts & oxide end-cap hardware (seated in bushings)
    bm_sh = bmesh.new()
    _add_cylinder_bm(bm_sh, 0.0085, 0.010, apex_z + 0.004, segs=36, center=(0.0, 0.0))
    bm_sx = bmesh.new()
    _add_cylinder_bm(bm_sx, 0.0085, -0.082, -0.012, segs=36)
    bmesh.ops.rotate(bm_sx, verts=bm_sx.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "Y"))
    bmesh.ops.translate(bm_sx, verts=bm_sx.verts, vec=(0.0, 0.0, apex_z))
    _merge_bm(bm_sh, bm_sx)
    m_sh = _recalc_and_uv(bm_sh, uv_scale=24.0)
    m_sh.name = "k006_shafts_mesh"
    obj_sh = bpy.data.objects.new("k006_shafts", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.data.materials.append(mat_chrome)

    # 3. Stationary flanged bronze bushings + corner mount bolts
    bm_bush = bmesh.new()
    _add_cylinder_bm(bm_bush, 0.015, 0.022, 0.032, segs=36, center=(0.0, 0.0))
    bm_bx = bmesh.new()
    _add_cylinder_bm(bm_bx, 0.015, -0.056, -0.044, segs=36)
    bmesh.ops.rotate(bm_bx, verts=bm_bx.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "Y"))
    bmesh.ops.translate(bm_bx, verts=bm_bx.verts, vec=(0.0, 0.0, apex_z))
    _merge_bm(bm_bush, bm_bx)
    m_bush = _recalc_and_uv(bm_bush, uv_scale=28.0)
    m_bush.name = "k006_bushings_mesh"
    obj_bush = bpy.data.objects.new("k006_bushings", m_bush)
    bpy.context.collection.objects.link(obj_bush)
    obj_bush.data.materials.append(mat_bronze)

    bm_bolts = bmesh.new()
    for sx in (-0.076, 0.046):
        for sy in (-0.042, 0.042):
            _add_cylinder_bm(bm_bolts, 0.0055, 0.013, 0.020, segs=6, center=(sx, sy))
    m_bolts = _recalc_and_uv(bm_bolts, uv_scale=30.0)
    m_bolts.name = "k006_mount_bolts_mesh"
    obj_bolts = bpy.data.objects.new("k006_mount_bolts", m_bolts)
    bpy.context.collection.objects.link(obj_bolts)
    obj_bolts.data.materials.append(mat_oxide)

    # 4. Rotating 24T phosphor-bronze output bevel gear (axis +Z, apex at (0,0,apex_z))
    bm_g2, z2_back = _make_bevel_gear_bm(z2, m, delta2, 0.016, 0.0086, phase=math.pi / z2)
    _add_cylinder_bm(bm_g2, 0.017, z2_back - 0.010, z2_back - 0.002, segs=40)
    m_g2 = _recalc_and_uv(bm_g2, uv_scale=28.0)
    m_g2.name = "k006_bevel_gear_24t_mesh"
    obj_g2 = bpy.data.objects.new("k006_bevel_gear_24t", m_g2)
    bpy.context.collection.objects.link(obj_g2)
    obj_g2.location = (0.0, 0.0, apex_z)
    obj_g2.data.materials.append(mat_bronze)

    # 5. Rotating 16T hardened-chrome input bevel pinion (axis +X, apex at (0,0,apex_z))
    bm_g1, z1_back = _make_bevel_gear_bm(z1, m, delta1, 0.016, 0.0086, phase=0.0)
    _add_cylinder_bm(bm_g1, 0.014, z1_back - 0.008, z1_back - 0.002, segs=36)
    m_g1 = _recalc_and_uv(bm_g1, uv_scale=28.0)
    m_g1.name = "k006_bevel_pinion_16t_mesh"
    obj_g1 = bpy.data.objects.new("k006_bevel_pinion_16t", m_g1)
    bpy.context.collection.objects.link(obj_g1)
    obj_g1.location = (0.0, 0.0, apex_z)
    obj_g1.data.materials.append(mat_chrome)

    # Rotate pinion so its local +Z points along +X (Ry(+90 deg)) and animate spin around X
    _add_spin_keyframes(obj_g1, axis_idx=0, turns=3.0, base_rot=(0.0, math.pi * 0.5, 0.0), frame_start=1, frame_end=61, steps=24)
    _add_spin_keyframes(obj_g2, axis_idx=2, turns=-2.0, base_rot=(0.0, 0.0, 0.0), frame_start=1, frame_end=61, steps=24)
    scene.frame_set(1)
