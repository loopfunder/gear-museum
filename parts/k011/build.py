import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv


def _recalc_and_uv(bm, uv_scale=22.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("_tmp")
    bm.to_mesh(mesh)
    bm.free()
    apply_box_uv(mesh, scale=uv_scale)
    return mesh


def _add_cylinder_bm(bm, radius, z0, z1, segs=32, center=(0.0, 0.0)):
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius,
        depth=z1 - z0, matrix=Matrix.Translation((center[0], center[1], 0.5 * (z0 + z1))),
    )


def _add_box_bm(bm, size_xyz, center_xyz):
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(center_xyz) @ Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0)),
    )


def _make_annular_extrude_y(r_out, r_in, y0, y1, z_center, segs=48):
    bm = bmesh.new()
    v_bo, v_bi, v_to, v_ti = [], [], [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        v_bo.append(bm.verts.new((r_out * ca, y0, z_center + r_out * sa)))
        v_bi.append(bm.verts.new((r_in * ca, y0, z_center + r_in * sa)))
        v_to.append(bm.verts.new((r_out * ca, y1, z_center + r_out * sa)))
        v_ti.append(bm.verts.new((r_in * ca, y1, z_center + r_in * sa)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((v_bo[i], v_bo[j], v_to[j], v_to[i]))
        bm.faces.new((v_bi[j], v_bi[i], v_ti[i], v_ti[j]))
        bm.faces.new((v_to[i], v_to[j], v_ti[j], v_ti[i]))
        bm.faces.new((v_bo[j], v_bo[i], v_bi[i], v_bi[j]))
    return bm


def _merge_bm(dst, src):
    me = bpy.data.meshes.new("_m")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)


def build_part():
    mat_dark = load_material("anodized_aluminum_dark")
    mat_oxide = load_material("oxide_black_steel")
    mat_chrome = load_material("hardened_chrome")

    zc = 0.046
    y_face = -0.026

    # 1. CNC-milled NEMA-23 L-bracket (z = 0.000 .. 0.088)
    bm_br = bmesh.new()
    # Horizontal slotted mounting base (z = 0.000 .. 0.009)
    _add_box_bm(bm_br, (0.090, 0.072, 0.009), (0.0, 0.005, 0.0045))
    # Vertical motor faceplate frame (4 border bars framing the 38.1mm pilot bore)
    # Left & right pillars
    for sx in (-0.031, 0.031):
        _add_box_bm(bm_br, (0.028, 0.009, 0.082), (sx, y_face, 0.047))
    # Bottom & top crossbars
    _add_box_bm(bm_br, (0.090, 0.009, 0.028), (0.0, y_face, 0.014))
    _add_box_bm(bm_br, (0.090, 0.009, 0.024), (0.0, y_face, 0.076))
    # Precision circular pilot bore ring (ID = 38.1mm -> r_in = 0.01905m)
    _merge_bm(bm_br, _make_annular_extrude_y(0.026, 0.01905, y_face - 0.006, y_face + 0.006, zc, segs=48))
    # Dual triangular stiffening gussets joining baseplate to faceplate
    for gx in (-0.040, 0.040):
        bm_g = bmesh.new()
        v = [
            bm_g.verts.new((gx - 0.0045, y_face + 0.004, 0.008)),
            bm_g.verts.new((gx - 0.0045, 0.036, 0.008)),
            bm_g.verts.new((gx - 0.0045, y_face + 0.004, 0.076)),
            bm_g.verts.new((gx + 0.0045, y_face + 0.004, 0.008)),
            bm_g.verts.new((gx + 0.0045, 0.036, 0.008)),
            bm_g.verts.new((gx + 0.0045, y_face + 0.004, 0.076)),
        ]
        bm_g.faces.new((v[0], v[1], v[2]))
        bm_g.faces.new((v[5], v[4], v[3]))
        bm_g.faces.new((v[0], v[3], v[4], v[1]))
        bm_g.faces.new((v[1], v[4], v[5], v[2]))
        bm_g.faces.new((v[2], v[5], v[3], v[0]))
        _merge_bm(bm_br, bm_g)

    m_br = _recalc_and_uv(bm_br, uv_scale=20.0)
    m_br.name = "k011_nema23_bracket_mesh"
    obj_br = bpy.data.objects.new("k011_nema23_bracket", m_br)
    bpy.context.collection.objects.link(obj_br)
    obj_br.data.materials.append(mat_dark)

    # 2. Machined chrome pilot bore datum ring collar
    bm_ring = _make_annular_extrude_y(0.0225, 0.01905, y_face - 0.0085, y_face - 0.004, zc, segs=48)
    m_ring = _recalc_and_uv(bm_ring, uv_scale=30.0)
    m_ring.name = "k011_pilot_collar_mesh"
    obj_ring = bpy.data.objects.new("k011_pilot_collar", m_ring)
    bpy.context.collection.objects.link(obj_ring)
    obj_ring.data.materials.append(mat_chrome)

    # 3. 4x captive M5 NEMA-23 faceplate bolts (47.14mm square pattern -> +-0.02357m) + 4 base bolts
    bm_bolts = bmesh.new()
    half_bc = 0.02357
    for sx in (-half_bc, half_bc):
        for sz in (zc - half_bc, zc + half_bc):
            bm_b = bmesh.new()
            _add_cylinder_bm(bm_b, 0.0042, -0.0085, 0.0085, segs=16)
            bmesh.ops.rotate(bm_b, verts=bm_b.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, "X"))
            bmesh.ops.translate(bm_b, verts=bm_b.verts, vec=(sx, y_face - 0.0015, sz))
            _merge_bm(bm_bolts, bm_b)
    for sx in (-0.028, 0.028):
        for sy in (-0.006, 0.026):
            _add_cylinder_bm(bm_bolts, 0.0048, 0.0085, 0.0145, segs=6, center=(sx, sy))
            _add_cylinder_bm(bm_bolts, 0.0070, 0.0082, 0.0102, segs=24, center=(sx, sy))

    m_bolts = _recalc_and_uv(bm_bolts, uv_scale=34.0)
    m_bolts.name = "k011_cap_screws_mesh"
    obj_bolts = bpy.data.objects.new("k011_cap_screws", m_bolts)
    bpy.context.collection.objects.link(obj_bolts)
    obj_bolts.data.materials.append(mat_oxide)
