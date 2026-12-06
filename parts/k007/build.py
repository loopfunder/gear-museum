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


def _involute_ring_pts(z_teeth, module_m, alpha_deg=20.0, steps=3, phase=0.0, internal=False):
    alpha = math.radians(alpha_deg)
    rp = 0.5 * module_m * z_teeth
    rb = rp * math.cos(alpha)
    ra = rp + (0.85 * module_m if not internal else 1.15 * module_m)
    rf = max(0.002, rp - (1.15 * module_m if not internal else 0.85 * module_m))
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


def _add_spin_keyframes(obj, axis_idx, turns, frame_start=1, frame_end=61, steps=24):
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
    mat_brass = load_material("brushed_brass")
    mat_chrome = load_material("hardened_chrome")
    mat_steel = load_material("machined_steel")
    mat_oxide = load_material("oxide_black_steel")

    m = 0.003
    zs, zp, zr = 12, 12, 36
    r_orbit = 0.5 * m * (zs + zp)  # 0.036 m

    # 1. Grounded 36T internal ring gear housing (z = 0.000 .. 0.036)
    ring_in = _involute_ring_pts(zr, m, alpha_deg=20.0, steps=3, phase=math.pi / zr, internal=True)
    ring_out = [(0.068 * math.cos(a), 0.068 * math.sin(a)) for a in (math.atan2(y, x) for x, y in ring_in)]
    bm_ring = _make_annular_extrude(ring_out, ring_in, 0.006, 0.036)
    # Bolted base flange (z = 0.000 .. 0.007) + central disc floor connecting outer ring to center post
    _add_cylinder_bm(bm_ring, 0.078, 0.0, 0.0065, segs=72)
    m_ring = _recalc_and_uv(bm_ring, uv_scale=16.0)
    m_ring.name = "k007_ring_housing_mesh"
    obj_ring = bpy.data.objects.new("k007_ring_housing", m_ring)
    bpy.context.collection.objects.link(obj_ring)
    obj_ring.data.materials.append(mat_dark)

    # 2. Stationary flange cap bolts (6x)
    bm_bolts = bmesh.new()
    for s in range(6):
        ang = s * math.pi / 3.0
        _add_cylinder_bm(bm_bolts, 0.004, 0.006, 0.012, segs=6, center=(0.072 * math.cos(ang), 0.072 * math.sin(ang)))
    m_bolts = _recalc_and_uv(bm_bolts, uv_scale=30.0)
    m_bolts.name = "k007_flange_bolts_mesh"
    obj_bolts = bpy.data.objects.new("k007_flange_bolts", m_bolts)
    bpy.context.collection.objects.link(obj_bolts)
    obj_bolts.data.materials.append(mat_oxide)

    # 3. Grounded central support post (z = 0.000 .. 0.044)
    bm_post = bmesh.new()
    _add_cylinder_bm(bm_post, 0.007, 0.0, 0.044, segs=36)
    m_post = _recalc_and_uv(bm_post, uv_scale=28.0)
    m_post.name = "k007_center_post_mesh"
    obj_post = bpy.data.objects.new("k007_center_post", m_post)
    bpy.context.collection.objects.link(obj_post)
    obj_post.data.materials.append(mat_chrome)

    # 4. Rotating 12T Chrome Sun Gear (z = 0.011 .. 0.034)
    sun_out = _involute_ring_pts(zs, m, alpha_deg=20.0, steps=4, phase=0.0)
    sun_in = [(0.0071 * math.cos(a), 0.0071 * math.sin(a)) for a in (math.atan2(y, x) for x, y in sun_out)]
    bm_sun = _make_annular_extrude(sun_out, sun_in, 0.011, 0.034)
    _merge_bm(bm_sun, _make_annular_extrude(
        [(0.013 * math.cos(2 * math.pi * i / 36), 0.013 * math.sin(2 * math.pi * i / 36)) for i in range(36)],
        [(0.0071 * math.cos(2 * math.pi * i / 36), 0.0071 * math.sin(2 * math.pi * i / 36)) for i in range(36)],
        0.006, 0.038, bevel=0.0004
    ))
    m_sun = _recalc_and_uv(bm_sun, uv_scale=28.0)
    m_sun.name = "k007_sun_gear_mesh"
    obj_sun = bpy.data.objects.new("k007_sun_gear", m_sun)
    bpy.context.collection.objects.link(obj_sun)
    obj_sun.data.materials.append(mat_chrome)

    # 5. Rotating 3-arm steel carrier spider + 3 planet pins (z = 0.005 .. 0.037)
    bm_car = bmesh.new()
    _add_cylinder_bm(bm_car, 0.016, 0.005, 0.011, segs=36)
    for k in range(3):
        ang = k * 2.0 * math.pi / 3.0
        bm_arm = bmesh.new()
        _add_box_bm(bm_arm, (r_orbit + 0.004, 0.016, 0.005), (0.5 * r_orbit, 0.0, 0.0085))
        bmesh.ops.rotate(bm_arm, verts=bm_arm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, "Z"))
        _merge_bm(bm_car, bm_arm)
        _add_cylinder_bm(bm_car, 0.0065, 0.006, 0.037, segs=28, center=(r_orbit * math.cos(ang), r_orbit * math.sin(ang)))
    m_car = _recalc_and_uv(bm_car, uv_scale=24.0)
    m_car.name = "k007_carrier_spider_mesh"
    obj_car = bpy.data.objects.new("k007_carrier_spider", m_car)
    bpy.context.collection.objects.link(obj_car)
    obj_car.data.materials.append(mat_steel)

    # 6. Three rotating 12T brass planet gears parented to carrier
    pl_out = _involute_ring_pts(zp, m, alpha_deg=20.0, steps=4, phase=math.pi / zp)
    pl_in = [(0.0066 * math.cos(a), 0.0066 * math.sin(a)) for a in (math.atan2(y, x) for x, y in pl_out)]
    bm_pl = _make_annular_extrude(pl_out, pl_in, 0.011, 0.034)
    m_pl = _recalc_and_uv(bm_pl, uv_scale=28.0)
    m_pl.name = "k007_planet_gear_mesh"

    planets = []
    for k in range(3):
        ang = k * 2.0 * math.pi / 3.0
        obj_p = bpy.data.objects.new(f"k007_planet_{k+1}", m_pl)
        bpy.context.collection.objects.link(obj_p)
        obj_p.parent = obj_car
        obj_p.location = (r_orbit * math.cos(ang), r_orbit * math.sin(ang), 0.0)
        obj_p.data.materials.append(mat_brass)
        planets.append(obj_p)

    # Planetary kinematics: carrier +1 turn, sun +4 turns, planets -3 turns relative to carrier
    _add_spin_keyframes(obj_car, axis_idx=2, turns=1.0, frame_start=1, frame_end=61, steps=24)
    _add_spin_keyframes(obj_sun, axis_idx=2, turns=4.0, frame_start=1, frame_end=61, steps=32)
    for obj_p in planets:
        _add_spin_keyframes(obj_p, axis_idx=2, turns=-3.0, frame_start=1, frame_end=61, steps=24)

    scene.frame_set(1)
