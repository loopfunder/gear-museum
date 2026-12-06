import bpy
import bmesh
import math
from mathutils import Vector, Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=30.0):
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
    if len(inner_pts) != n:
        raise ValueError("outer_pts and inner_pts must match length")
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
        edges = [e for e in bm.edges if any(abs(v.co.z - z1) < 1e-6 for v in e.verts) and all(abs(v.co.z - z1) < 1e-6 for v in e.verts)]
        edges += [e for e in bm.edges if all(abs(v.co.z - z0) < 1e-6 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES")
    return bm


def _involute_ring_pts(z_teeth, module_m, alpha_deg=20.0, steps=4):
    alpha = math.radians(alpha_deg)
    rp = 0.5 * module_m * z_teeth
    rb = rp * math.cos(alpha)
    ra = rp + module_m
    rf = max(0.002, rp - 1.25 * module_m)
    inv_a = math.tan(alpha) - alpha
    half_tooth_p = math.pi / (2.0 * z_teeth)

    def flank_angle(r):
        if r <= rb:
            return half_tooth_p + inv_a
        c = max(-1.0, min(1.0, rb / r))
        phi = math.acos(c)
        inv_phi = math.tan(phi) - phi
        return half_tooth_p + inv_a - inv_phi

    pts = []
    r_start = max(rb, rf)
    for k in range(z_teeth):
        center = 2.0 * math.pi * k / z_teeth
        # Root fillet start
        a_root0 = center - flank_angle(r_start) - 0.14 * (2.0 * math.pi / z_teeth)
        pts.append((rf * math.cos(a_root0), rf * math.sin(a_root0)))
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
        a_root1 = center + flank_angle(r_start) + 0.14 * (2.0 * math.pi / z_teeth)
        pts.append((rf * math.cos(a_root1), rf * math.sin(a_root1)))
    return pts, rf, ra


def _circle_with_keyway_pts(n_pts, radius, key_w=0.006, key_d=0.0028):
    pts = []
    half_ang = math.asin(min(0.95, (key_w * 0.5) / radius))
    for i in range(n_pts):
        a = 2.0 * math.pi * i / n_pts
        # Place keyway centered at +Y (pi/2)
        da = ((a - math.pi * 0.5 + math.pi) % (2.0 * math.pi)) - math.pi
        if abs(da) < half_ang:
            pts.append((radius * math.cos(a), (radius + key_d)))
        else:
            pts.append((radius * math.cos(a), radius * math.sin(a)))
    return pts


def _add_cylinder_bm(bm, radius, z0, z1, segs=48, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=z1 - z0,
        matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _add_box_bm(bm, size_xyz, center_xyz):
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation(center_xyz) @ Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0)),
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

    mat_brass = load_material("brushed_brass")
    mat_bronze = load_material("phosphor_bronze")
    mat_chrome = load_material("hardened_chrome")
    mat_oxide = load_material("oxide_black_steel")

    # 1. Grounded stationary thrust pedestal collar (z = 0.000 .. 0.005)
    bm_col = bmesh.new()
    n_col = 64
    outer_col = [(0.026 * math.cos(2 * math.pi * i / n_col), 0.026 * math.sin(2 * math.pi * i / n_col)) for i in range(n_col)]
    inner_col = [(0.0108 * math.cos(2 * math.pi * i / n_col), 0.0108 * math.sin(2 * math.pi * i / n_col)) for i in range(n_col)]
    bm_col = _make_annular_extrude(outer_col, inner_col, 0.0, 0.005, bevel=0.0005)
    m_col = _recalc_and_uv(bm_col, uv_scale=12.0)
    m_col.name = "k001_thrust_collar_mesh"
    obj_col = bpy.data.objects.new("k001_thrust_collar", m_col)
    bpy.context.collection.objects.link(obj_col)
    obj_col.data.materials.append(mat_bronze)

    # 2. Stationary grounded hardened chrome center mandrel + DIN key feather (z = 0.000 .. 0.048)
    bm_pin = bmesh.new()
    _add_cylinder_bm(bm_pin, 0.011, 0.0, 0.048, segs=48)
    _add_box_bm(bm_pin, (0.0056, 0.0055, 0.045), (0.0, 0.0112, 0.0225))
    # Flanged base foot under pin at z=0
    _add_cylinder_bm(bm_pin, 0.018, 0.0, 0.003, segs=48)
    m_pin = _recalc_and_uv(bm_pin, uv_scale=14.0)
    m_pin.name = "k001_center_mandrel_mesh"
    obj_pin = bpy.data.objects.new("k001_center_mandrel", m_pin)
    bpy.context.collection.objects.link(obj_pin)
    obj_pin.data.materials.append(mat_chrome)

    # 3. Rotating 24T M4 involute gear rim + web + ribs + stepped keyway hub (z = 0.0045 .. 0.042)
    outer_pts, rf, ra = _involute_ring_pts(24, 0.004, alpha_deg=20.0, steps=4)
    r_rim_in = 0.036
    inner_rim = [(r_rim_in * math.cos(a), r_rim_in * math.sin(a)) for a in (math.atan2(y, x) for x, y in outer_pts)]
    bm_gear = _make_annular_extrude(outer_pts, inner_rim, 0.008, 0.036, bevel=0.0)

    # Recessed central web (z = 0.016 .. 0.028) joining rim to hub
    n_w = 64
    w_out = [(0.0372 * math.cos(2 * math.pi * i / n_w), 0.0372 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    w_in = [(0.019 * math.cos(2 * math.pi * i / n_w), 0.019 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    bm_web = _make_annular_extrude(w_out, w_in, 0.016, 0.028)

    # Stepped boss hub with DIN 6885 keyway (z = 0.0045 .. 0.042)
    h_out = [(0.021 * math.cos(2 * math.pi * i / n_w), 0.021 * math.sin(2 * math.pi * i / n_w)) for i in range(n_w)]
    h_in = _circle_with_keyway_pts(n_w, 0.0112, key_w=0.006, key_d=0.0028)
    bm_hub = _make_annular_extrude(h_out, h_in, 0.0045, 0.042, bevel=0.0006)

    # Merge web, hub, and 6 radial stiffening ribs into bm_gear
    for src_bm in (bm_web, bm_hub):
        me_tmp = bpy.data.meshes.new("_merge")
        src_bm.to_mesh(me_tmp)
        src_bm.free()
        bm_gear.from_mesh(me_tmp)
        bpy.data.meshes.remove(me_tmp)

    for s in range(6):
        ang = s * math.pi / 3.0
        bm_rib = bmesh.new()
        _add_box_bm(bm_rib, (0.0185, 0.0055, 0.020), (0.0285, 0.0, 0.022))
        bmesh.ops.rotate(bm_rib, verts=bm_rib.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, "Z"))
        me_r = bpy.data.meshes.new("_rib")
        bm_rib.to_mesh(me_r)
        bm_rib.free()
        bm_gear.from_mesh(me_r)
        bpy.data.meshes.remove(me_r)

    m_gear = _recalc_and_uv(bm_gear, uv_scale=32.0)
    m_gear.name = "k001_spur_gear_mesh"
    obj_gear = bpy.data.objects.new("k001_spur_gear", m_gear)
    bpy.context.collection.objects.link(obj_gear)
    obj_gear.data.materials.append(mat_brass)

    # 4. Captive M5 set screw in hub collar (parented to rotating gear)
    bm_scr = bmesh.new()
    _add_cylinder_bm(bm_scr, 0.0026, -0.004, 0.004, segs=16)
    bmesh.ops.rotate(bm_scr, verts=bm_scr.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "Y"))
    bmesh.ops.translate(bm_scr, verts=bm_scr.verts, vec=(0.0195, 0.0, 0.038))
    m_scr = _recalc_and_uv(bm_scr, uv_scale=20.0)
    m_scr.name = "k001_set_screw_mesh"
    obj_scr = bpy.data.objects.new("k001_set_screw", m_scr)
    bpy.context.collection.objects.link(obj_scr)
    obj_scr.parent = obj_gear
    obj_scr.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_gear, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
