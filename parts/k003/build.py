import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=8.0):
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


def _involute_ring_pts(z_teeth, module_m, alpha_deg=20.0, steps=4, phase=0.0):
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
    return pts


def _add_cylinder_bm(bm, radius, z0, z1, segs=40, center=(0.0, 0.0)):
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


def _merge_bm(dst, src):
    me = bpy.data.meshes.new("_tmp_m")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)


def _add_spin_keyframes(obj, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=12):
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
    mat_chrome = load_material("hardened_chrome")
    mat_oxide = load_material("oxide_black_steel")

    m = 0.004
    z1, z2 = 16, 32
    x1, x2 = -0.048, 0.048  # center distance = m*(16+32)/2 = 0.096m

    # 1. Grounded cast-iron dual-pillar baseplate (z = 0.000 .. 0.014)
    bm_base = bmesh.new()
    _add_box_bm(bm_base, (0.200, 0.120, 0.012), (0.0, 0.0, 0.006))
    # Two raised bearing pillar bosses at x1, x2
    _add_cylinder_bm(bm_base, 0.024, 0.011, 0.017, segs=40, center=(x1, 0.0))
    _add_cylinder_bm(bm_base, 0.028, 0.011, 0.017, segs=48, center=(x2, 0.0))
    # Corner mounting pads
    for sx in (-0.084, 0.084):
        for sy in (-0.044, 0.044):
            _add_cylinder_bm(bm_base, 0.012, 0.0, 0.014, segs=24, center=(sx, sy))
    m_base = _recalc_and_uv(bm_base, uv_scale=18.0)
    m_base.name = "k003_baseplate_mesh"
    obj_base = bpy.data.objects.new("k003_baseplate", m_base)
    bpy.context.collection.objects.link(obj_base)
    obj_base.data.materials.append(mat_iron)

    # 2. Corner hex bolts + shaft retaining collars (stationary)
    bm_hw = bmesh.new()
    for sx in (-0.084, 0.084):
        for sy in (-0.044, 0.044):
            _add_cylinder_bm(bm_hw, 0.0065, 0.0135, 0.021, segs=6, center=(sx, sy))
    _add_cylinder_bm(bm_hw, 0.014, 0.046, 0.052, segs=32, center=(x1, 0.0))
    _add_cylinder_bm(bm_hw, 0.016, 0.046, 0.052, segs=32, center=(x2, 0.0))
    m_hw = _recalc_and_uv(bm_hw, uv_scale=30.0)
    m_hw.name = "k003_hardware_mesh"
    obj_hw = bpy.data.objects.new("k003_hardware", m_hw)
    bpy.context.collection.objects.link(obj_hw)
    obj_hw.data.materials.append(mat_oxide)

    # 3. Stationary chrome shafts rooted in baseplate (z = 0.010 .. 0.058)
    bm_sh = bmesh.new()
    _add_cylinder_bm(bm_sh, 0.009, 0.010, 0.058, segs=36, center=(x1, 0.0))
    _add_cylinder_bm(bm_sh, 0.011, 0.010, 0.058, segs=36, center=(x2, 0.0))
    m_sh = _recalc_and_uv(bm_sh, uv_scale=28.0)
    m_sh.name = "k003_shafts_mesh"
    obj_sh = bpy.data.objects.new("k003_shafts", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.data.materials.append(mat_chrome)

    # 4. Rotating 16T steel pinion at x1 (tooth points along +X at angle 0)
    p_out = _involute_ring_pts(z1, m, alpha_deg=20.0, steps=4, phase=0.0)
    p_in = [(0.0091 * math.cos(a), 0.0091 * math.sin(a)) for a in (math.atan2(y, x) for x, y in p_out)]
    bm_pinion = _make_annular_extrude(p_out, p_in, 0.019, 0.043)
    n_h = 48
    h_out = [(0.018 * math.cos(2 * math.pi * i / n_h), 0.018 * math.sin(2 * math.pi * i / n_h)) for i in range(n_h)]
    h_in = [(0.0091 * math.cos(2 * math.pi * i / n_h), 0.0091 * math.sin(2 * math.pi * i / n_h)) for i in range(n_h)]
    _merge_bm(bm_pinion, _make_annular_extrude(h_out, h_in, 0.0165, 0.0465, bevel=0.0005))
    m_pinion = _recalc_and_uv(bm_pinion, uv_scale=32.0)
    m_pinion.name = "k003_pinion_16t_mesh"
    obj_pinion = bpy.data.objects.new("k003_pinion_16t", m_pinion)
    bpy.context.collection.objects.link(obj_pinion)
    obj_pinion.location = (x1, 0.0, 0.0)
    obj_pinion.data.materials.append(mat_steel)

    # 5. Rotating 32T spoked brass bull gear at x2 (phase = pi/32 so gap faces -X toward pinion)
    b_out = _involute_ring_pts(z2, m, alpha_deg=20.0, steps=4, phase=math.pi / z2)
    b_in = [(0.048 * math.cos(a), 0.048 * math.sin(a)) for a in (math.atan2(y, x) for x, y in b_out)]
    bm_bull = _make_annular_extrude(b_out, b_in, 0.019, 0.043)
    # Recessed web + hub + 6 radial spokes
    w_out = [(0.0492 * math.cos(2 * math.pi * i / 64), 0.0492 * math.sin(2 * math.pi * i / 64)) for i in range(64)]
    w_in = [(0.020 * math.cos(2 * math.pi * i / 64), 0.020 * math.sin(2 * math.pi * i / 64)) for i in range(64)]
    _merge_bm(bm_bull, _make_annular_extrude(w_out, w_in, 0.026, 0.036))
    bh_out = [(0.022 * math.cos(2 * math.pi * i / 48), 0.022 * math.sin(2 * math.pi * i / 48)) for i in range(48)]
    bh_in = [(0.0111 * math.cos(2 * math.pi * i / 48), 0.0111 * math.sin(2 * math.pi * i / 48)) for i in range(48)]
    _merge_bm(bm_bull, _make_annular_extrude(bh_out, bh_in, 0.0165, 0.0465, bevel=0.0005))
    for s in range(6):
        bm_rib = bmesh.new()
        _add_box_bm(bm_rib, (0.029, 0.006, 0.018), (0.0345, 0.0, 0.031))
        bmesh.ops.rotate(bm_rib, verts=bm_rib.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(s * math.pi / 3.0, 3, "Z"))
        _merge_bm(bm_bull, bm_rib)

    m_bull = _recalc_and_uv(bm_bull, uv_scale=30.0)
    m_bull.name = "k003_bull_gear_32t_mesh"
    obj_bull = bpy.data.objects.new("k003_bull_gear_32t", m_bull)
    bpy.context.collection.objects.link(obj_bull)
    obj_bull.location = (x2, 0.0, 0.0)
    obj_bull.data.materials.append(mat_brass)

    # Exact -2:1 ratio animation
    _add_spin_keyframes(obj_pinion, axis_idx=2, turns=2.0, frame_start=1, frame_end=61, steps=16)
    _add_spin_keyframes(obj_bull, axis_idx=2, turns=-1.0, frame_start=1, frame_end=61, steps=16)
    scene.frame_set(1)
