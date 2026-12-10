"""Kestrel Workshop builder for k017: Split Shaft Collar Clamp 25mm (CC0-1.0).

Two-piece clamping collar for a 25 mm shaft (45 mm OD, 13 mm wide, 0.5 mm
chamfers) split on the XZ plane with a 0.6 mm relief gap, closed by two
opposing M6 socket cap screws that sit on milled spot faces. The collar lies
on its face at z = 0 and is shown clamped around a short chrome shaft stub.
"""
import bpy
import bmesh
import math
from mathutils import Matrix
from kit.lib.materials import load_material, apply_box_uv

R_BORE = 0.0125
R_OUT = 0.0225
WIDTH = 0.013
CHAMF = 0.0006
GAP = 0.0003
SPOT_Y = 0.0108
SCREW_X = 0.0182
SCREW_Z = WIDTH * 0.5


def _finish(bm, name, mat, uv_scale=40.0, smooth=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    apply_box_uv(me, scale=uv_scale)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def _half_loop(sign, r_out, r_in, flat_side, n=48):
    """Outer and inner point lists for one collar half (y*sign >= GAP)."""
    a0 = math.asin(GAP / r_out)
    outer = []
    inner = []
    for i in range(n + 1):
        t = a0 + (math.pi - 2 * a0) * i / n
        x = r_out * math.cos(t)
        y = r_out * math.sin(t)
        if x * flat_side > 0 and y > SPOT_Y:
            y = SPOT_Y
        outer.append((x, y * sign))
        ti = math.asin(GAP / r_in) + (math.pi - 2 * math.asin(GAP / r_in)) * i / n
        inner.append((r_in * math.cos(ti), r_in * math.sin(ti) * sign))
    return outer, inner


def _collar_half(name, sign, flat_side, mat):
    bm = bmesh.new()
    levels = [(0.0, CHAMF), (CHAMF, 0.0), (WIDTH - CHAMF, 0.0), (WIDTH, CHAMF)]
    rings = []
    for z, c in levels:
        o, i = _half_loop(sign, R_OUT - c, R_BORE + c, flat_side)
        rings.append(([bm.verts.new((x, y, z)) for x, y in o], [bm.verts.new((x, y, z)) for x, y in i]))
    n = len(rings[0][0])
    for k in range(len(rings) - 1):
        (o0, i0), (o1, i1) = rings[k], rings[k + 1]
        for j in range(n - 1):
            bm.faces.new((o0[j], o0[j + 1], o1[j + 1], o1[j]))
            bm.faces.new((i0[j + 1], i0[j], i1[j], i1[j + 1]))
        for j in (0, n - 1):
            bm.faces.new((o0[j], i0[j], i1[j], o1[j]))
    for o, i in (rings[0], rings[-1]):
        for j in range(n - 1):
            bm.faces.new((o[j], o[j + 1], i[j + 1], i[j]))
    return _finish(bm, name, mat, uv_scale=36.0)


def _lathe_y(bm, profile, segs, x, y_dir, z):
    """Revolve (r, t) profile about an axis parallel to Y through (x, *, z); t along y_dir."""
    rings = []
    for r, t in profile:
        if r < 1e-9:
            rings.append([bm.verts.new((x, t * y_dir, z))])
            continue
        ring = []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            ring.append(bm.verts.new((x + r * math.cos(a), t * y_dir, z + r * math.sin(a))))
        rings.append(ring)
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[s], b[s1]))
            elif len(b) == 1:
                bm.faces.new((a[s], b[0], a[s1]))
            else:
                bm.faces.new((a[s], b[s], b[s1], a[s1]))


def _cap_screw(name, x, y_dir, mat):
    bm = bmesh.new()
    head = [(0.0, -0.0050), (0.0026, -0.0050), (0.003, -0.0044),
            (0.003, SPOT_Y), (0.005, SPOT_Y), (0.005, SPOT_Y + 0.0056), (0.0046, SPOT_Y + 0.006),
            (0.0026, SPOT_Y + 0.006), (0.0026, SPOT_Y + 0.0032), (0.0, SPOT_Y + 0.0032)]
    _lathe_y(bm, head, 32, x, y_dir, SCREW_Z)
    return _finish(bm, name, mat, uv_scale=60.0, smooth=True)


def _socket_hex(name, x, y_dir, mat):
    bm = bmesh.new()
    prof = [(0.0, SPOT_Y + 0.0033), (0.00255, SPOT_Y + 0.0033), (0.00255, SPOT_Y + 0.0059), (0.0, SPOT_Y + 0.0059)]
    _lathe_y(bm, prof, 6, x, y_dir, SCREW_Z)
    return _finish(bm, name, mat, uv_scale=60.0)


def _shaft(name, mat):
    bm = bmesh.new()
    prof = [(0.0, 0.0), (R_BORE, 0.0), (R_BORE, 0.034), (R_BORE - 0.0006, 0.0346), (0.0, 0.0346)]
    rings = []
    segs = 64
    for r, z in prof:
        if r < 1e-9:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * s / segs), r * math.sin(2 * math.pi * s / segs), z)) for s in range(segs)])
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[s1], b[s]))
            elif len(b) == 1:
                bm.faces.new((a[s], a[s1], b[0]))
            else:
                bm.faces.new((a[s], a[s1], b[s1], b[s]))
    return _finish(bm, name, mat, uv_scale=90.0, smooth=True)


def build_part():
    collar = load_material("oxide_black_steel")
    screw = load_material("hardened_chrome")
    shaft = load_material("machined_steel")
    _collar_half("k017_collar_upper", 1.0, 1.0, collar)
    _collar_half("k017_collar_lower", -1.0, -1.0, collar)
    _cap_screw("k017_cap_screw_east", SCREW_X, 1.0, screw)
    _cap_screw("k017_cap_screw_west", -SCREW_X, -1.0, screw)
    _socket_hex("k017_hex_socket_east", SCREW_X, 1.0, collar)
    _socket_hex("k017_hex_socket_west", -SCREW_X, -1.0, collar)
    _shaft("k017_shaft_stub", shaft)
