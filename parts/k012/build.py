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


def _add_cylinder_x(bm, radius, x0, x1, segs=48, center_yz=(0.0, 0.0)):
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

    mat_steel = load_material("machined_steel")
    mat_cobalt = load_material("anodized_aluminum_cobalt")
    mat_rubber = load_material("matte_nitrile_rubber")
    mat_oxide = load_material("oxide_black_steel")
    mat_chrome = load_material("hardened_chrome")

    zc = 0.040
    r_hub = 0.028

    # 1. Grounded machined-steel inspection saddle with twin shaft support pedestals (z = 0.000 .. 0.044)
    bm_stand = bmesh.new()
    _add_box_bm(bm_stand, (0.128, 0.068, 0.010), (0.0, 0.0, 0.005))
    for sx in (-0.052, 0.052):
        _add_box_bm(bm_stand, (0.016, 0.042, zc - 0.006), (sx, 0.0, 0.5 * (zc - 0.006) + 0.005))
        _add_cylinder_x(bm_stand, 0.016, sx - 0.008, sx + 0.008, segs=36, center_yz=(0.0, zc))
    m_stand = _recalc_and_uv(bm_stand, uv_scale=18.0)
    m_stand.name = "k012_inspection_stand_mesh"
    obj_stand = bpy.data.objects.new("k012_inspection_stand", m_stand)
    bpy.context.collection.objects.link(obj_stand)
    obj_stand.data.materials.append(mat_steel)

    # 2. Stationary grounded chrome shaft stubs seated inside pedestals
    bm_sh = bmesh.new()
    _add_cylinder_x(bm_sh, 0.010, -0.066, -0.010, segs=32, center_yz=(0.0, zc))
    _add_cylinder_x(bm_sh, 0.010, 0.010, 0.066, segs=32, center_yz=(0.0, zc))
    m_sh = _recalc_and_uv(bm_sh, uv_scale=28.0)
    m_sh.name = "k012_shaft_stubs_mesh"
    obj_sh = bpy.data.objects.new("k012_shaft_stubs", m_sh)
    bpy.context.collection.objects.link(obj_sh)
    obj_sh.data.materials.append(mat_chrome)

    # 3. Rotating coupling assembly around X axis (centered at (0, 0, zc))
    # Left & right cobalt anodized hubs with orthogonal tongue tenons
    bm_hubs = bmesh.new()
    # Left hub + horizontal Y-axis drive tenon
    _add_cylinder_x(bm_hubs, r_hub, -0.036, -0.011, segs=48)
    _add_box_bm(bm_hubs, (0.010, r_hub * 1.92, 0.011), (-0.007, 0.0, 0.0))
    # Right hub + vertical Z-axis drive tenon
    _add_cylinder_x(bm_hubs, r_hub, 0.011, 0.036, segs=48)
    _add_box_bm(bm_hubs, (0.010, 0.011, r_hub * 1.92), (0.007, 0.0, 0.0))
    m_hubs = _recalc_and_uv(bm_hubs, uv_scale=24.0)
    m_hubs.name = "k012_cobalt_hubs_mesh"
    obj_hubs = bpy.data.objects.new("k012_cobalt_hubs", m_hubs)
    bpy.context.collection.objects.link(obj_hubs)
    obj_hubs.location = (0.0, 0.0, zc)
    obj_hubs.data.materials.append(mat_cobalt)

    # Central nitrile elastomer cross-slider disc engaging both orthogonal tenons (parented to hubs)
    bm_disc = bmesh.new()
    # Four quadrant pads forming the two orthogonal cross-slots around the hubs' tenons
    for sy in (-1, 1):
        for sz in (-1, 1):
            _add_box_bm(bm_disc, (0.022, 0.017, 0.017), (0.0, sy * 0.0145, sz * 0.0145))
    # Central core web connecting all 4 quadrants tightly
    _add_cylinder_x(bm_disc, r_hub * 0.96, -0.004, 0.004, segs=48)
    m_disc = _recalc_and_uv(bm_disc, uv_scale=26.0)
    m_disc.name = "k012_slider_disc_mesh"
    obj_disc = bpy.data.objects.new("k012_slider_disc", m_disc)
    bpy.context.collection.objects.link(obj_disc)
    obj_disc.parent = obj_hubs
    obj_disc.data.materials.append(mat_rubber)

    # Oxide-black clamp screws on hubs (parented to hubs)
    bm_cl = bmesh.new()
    for sx in (-0.025, 0.025):
        bmesh.ops.create_cone(
            bm_cl, cap_ends=True, cap_tris=False, segments=6, radius1=0.004, radius2=0.004, depth=0.012,
            matrix=Matrix.Translation((sx, 0.0, r_hub * 0.85)),
        )
    m_cl = _recalc_and_uv(bm_cl, uv_scale=34.0)
    m_cl.name = "k012_clamp_bolts_mesh"
    obj_cl = bpy.data.objects.new("k012_clamp_bolts", m_cl)
    bpy.context.collection.objects.link(obj_cl)
    obj_cl.parent = obj_hubs
    obj_cl.data.materials.append(mat_oxide)

    _add_spin_keyframes(obj_hubs, axis_idx=0, turns=1.0, frame_start=1, frame_end=61, steps=8)
    scene.frame_set(1)
