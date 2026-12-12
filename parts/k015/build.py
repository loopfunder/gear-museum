"""
k015 - Internal Ring Gear 40T M4 (flanged, with grounded mounting collar).

Original exhibit by ~studio-vet-gamma-r2. CC0 maintainer revision.
Deterministic Blender 5.3.0 bmesh build. Blender +Z is up; units are metres.
The gear axis is vertical; the cast-iron mounting collar sits on Z = 0 and the
flanged ring gear sits on the collar. Twelve M10 socket head cap screws with
brass washers clamp the flange on the external bolt circle, and six M8 screws
hold the collar down on its outer foot circle.

Tooth form: internal involute, module 4 mm, 40 teeth, 20 deg pressure angle.
  pitch diameter 160 mm, internal tip (minor) diameter 152 mm,
  root (major) diameter 170 mm, 0.6 mm chamfer on both tooth ends.
"""

import bpy
import bmesh
import math
from kit.lib.materials import load_material, apply_box_uv

SLOT = "k015"

# ---------------------------------------------------------------- gear data
MODULE = 0.004
TEETH = 40
PRESSURE = math.radians(20.0)
R_PITCH = MODULE * TEETH * 0.5            # 0.080
R_BASE = R_PITCH * math.cos(PRESSURE)     # 0.07518
R_TIP = R_PITCH - MODULE                  # 0.076 (internal addendum points inward)
R_ROOT = R_PITCH + 1.25 * MODULE          # 0.085
TOOTH_CHAMFER = 0.0006

# ---------------------------------------------------------------- body data
Z_COLLAR = 0.016          # collar top / gear seat
Z_FLANGE = 0.032          # flange top face
Z_TOP = 0.068             # gear rim top face (face width 52 mm)
R_RIM = 0.102
R_FLANGE = 0.135
R_COLLAR_IN = 0.093
R_COLLAR_OUT = 0.160
EDGE = 0.0015             # general edge chamfer
FILLET = 0.003            # rim-to-flange fillet radius
N_AROUND = 160

BOLT_CIRCLE = 0.119
BOLT_COUNT = 12
FOOT_CIRCLE = 0.1475
FOOT_COUNT = 6

TAU = 2.0 * math.pi


def _inv(a):
    return math.tan(a) - a


def _gap_half_angle(r):
    """Half angular width of an internal-gear tooth space at radius r."""
    a = math.acos(min(1.0, R_BASE / r))
    return math.pi / (2.0 * TEETH) + _inv(PRESSURE) - _inv(a)


def _bore_profile(offset):
    """Closed (angle, radius) list of the toothed bore, CCW from angle 0.

    offset > 0 widens every tooth space by that normal distance (chamfer ring).
    """
    rt = R_TIP + offset
    rr = R_ROOT + offset
    pitch = TAU / TEETH
    nf, nt, nr = 7, 3, 2

    def sig(r):
        return _gap_half_angle(r) + offset / r

    flank = [rt + (rr - rt) * (k / nf) ** 1.7 for k in range(nf + 1)]
    pts = []
    for t in range(TEETH):
        g = t * pitch
        s_root = sig(rr)
        for k in range(nr):
            pts.append((g + s_root * k / nr, rr))
        for r in reversed(flank):
            pts.append((g + sig(r), r))
        a0 = g + sig(rt)
        a1 = g + pitch - sig(rt)
        for k in range(1, nt):
            pts.append((a0 + (a1 - a0) * k / nt, rt))
        for r in flank:
            pts.append((g + pitch - sig(r), r))
        for k in range(1, nr):
            pts.append((g + pitch - s_root + s_root * k / nr, rr))
    return pts


def _ring_from_polar(bm, polar, z, ox=0.0, oy=0.0):
    return [bm.verts.new((ox + r * math.cos(a), oy + r * math.sin(a), z)) for a, r in polar]


def _circle_ring(bm, r, z, n, ox=0.0, oy=0.0, phase=0.0):
    return _ring_from_polar(bm, [(phase + TAU * k / n, r) for k in range(n)], z, ox, oy)


def _bridge(bm, ra, rb):
    n = len(ra)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ra[i], ra[j], rb[j], rb[i]))


def _zipper(bm, ring_a, ang_a, ring_b, ang_b):
    """Triangulate between two closed rings with different vertex counts."""
    n, m = len(ring_a), len(ring_b)
    i = j = 0
    while i < n or j < m:
        na = ang_a[i + 1] if i + 1 < n else ang_a[0] + TAU
        nb = ang_b[j + 1] if j + 1 < m else ang_b[0] + TAU
        if i < n and (j >= m or na <= nb):
            bm.faces.new((ring_a[i % n], ring_a[(i + 1) % n], ring_b[j % m]))
            i += 1
        else:
            bm.faces.new((ring_a[i % n], ring_b[(j + 1) % m], ring_b[j % m]))
            j += 1


def _fan(bm, ring, center):
    n = len(ring)
    for i in range(n):
        bm.faces.new((ring[i], ring[(i + 1) % n], center))


def _revolve(bm, profile, n, ox=0.0, oy=0.0, z0=0.0, closed=False, phase=0.0):
    rings = [_circle_ring(bm, r, z0 + z, n, ox, oy, phase) for r, z in profile]
    for k in range(len(rings) - 1):
        _bridge(bm, rings[k], rings[k + 1])
    if closed:
        _bridge(bm, rings[-1], rings[0])
    return rings


def _hex_ring(bm, across_flats, z, n, ox, oy, phase):
    ap = across_flats * 0.5
    step = math.pi / 3.0
    seg = TAU / n
    # rotate the hexagon so all six corners land exactly on sample angles
    skew = math.ceil((math.pi / 6.0) / seg - 1e-9) * seg - math.pi / 6.0
    pts = []
    for k in range(n):
        a = TAU * k / n - skew
        nearest = round(a / step) * step
        pts.append((phase + a + skew, ap / math.cos(a - nearest)))
    return _ring_from_polar(bm, pts, z, ox, oy)


def _socket_head_screw(bm, ox, oy, z0, d_head, k_head, s_hex, t_hex, n=36):
    """ISO 4762 style socket head: chamfered crown, hex socket and drill-point floor."""
    rh = d_head * 0.5
    c = 0.06 * d_head
    phase = math.pi / n
    profile = [
        (rh - 0.0003, 0.0),
        (rh, 0.0003),
        (rh, k_head - c),
        (rh - c * 0.45, k_head - c * 0.25),
        (rh - c, k_head),
        (s_hex * 0.5 / math.cos(math.pi / 6.0) + 0.0004, k_head),
    ]
    rings = _revolve(bm, profile, n, ox, oy, z0, phase=phase)
    center_bottom = bm.verts.new((ox, oy, z0))
    _fan(bm, rings[0], center_bottom)
    hex_top = _hex_ring(bm, s_hex, z0 + k_head - 0.0002, n, ox, oy, phase)
    _bridge(bm, rings[-1], hex_top)
    hex_low = _hex_ring(bm, s_hex, z0 + k_head - t_hex, n, ox, oy, phase)
    _bridge(bm, hex_top, hex_low)
    tip = bm.verts.new((ox, oy, z0 + k_head - t_hex - s_hex * 0.3))
    _fan(bm, hex_low, tip)


def _washer(bm, ox, oy, z0, d_in, d_out, h, n=36):
    ri, ro = d_in * 0.5, d_out * 0.5
    e = min(0.0004, h * 0.2)
    profile = [(ri, 0.0), (ro, 0.0), (ro, h - e), (ro - e, h), (ri, h)]
    _revolve(bm, profile, n, ox, oy, z0, closed=True)


def _wrap(d):
    while d > math.pi:
        d -= TAU
    while d <= -math.pi:
        d += TAU
    return d


def _turned_uv(bm, scale, r_ref, bore=None):
    """Seamless UVs for a turned part.

    Flat faces (|nz| > 0.8) get planar XY, walls get a cylindrical unwrap whose
    circumference is an integer number of texture tiles, and tooth-bore faces
    (vertices listed in `bore`) are unwrapped by arc length along the tooth form.
    """
    uv = bm.loops.layers.uv.verify()
    tiles = max(1, round(TAU * r_ref * scale))
    if bore is not None:
        s_of, perim = bore
        s_scale = max(1, round(perim * scale)) / perim
    for f in bm.faces:
        n = f.normal
        if abs(n.z) > 0.8:
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.x * scale, lp.vert.co.y * scale)
            continue
        if bore is not None and all(v in s_of for v in f.verts):
            vals = [s_of[v] for v in f.verts]
            hi = max(vals)
            for lp in f.loops:
                sv = s_of[lp.vert]
                if hi - sv > perim * 0.5:
                    sv += perim
                lp[uv].uv = (sv * s_scale, lp.vert.co.z * scale)
            continue
        c = f.calc_center_median()
        ac = math.atan2(c.y, c.x)
        for lp in f.loops:
            co = lp.vert.co
            a = ac + _wrap(math.atan2(co.y, co.x) - ac)
            lp[uv].uv = (a / TAU * tiles, co.z * scale)


def _finish_object(bm, name, material, uv_scale, sharp_deg=32.0, turned=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    limit = math.radians(sharp_deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) != 2 or e.calc_face_angle(0.0) > limit:
            e.smooth = False
    if turned is not None:
        _turned_uv(bm, uv_scale, turned[0], turned[1])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if turned is None:
        apply_box_uv(mesh, scale=uv_scale)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _pitch_scale(bm, rim):
    """Inlaid annular witness scale. Tooth centres every 9°, major marks every 45°."""
    paint = [0.0, .43, .57, .75]
    rows = []
    for r, depth in [(.099, 0), (.0986, .0004), (.098, .0004), (.0974, .0004),
                     (.0944, .0004), (.0922, .0004), (.0916, .0004),
                     (.091, .0004), (.0906, 0)]:
        coords = [(TAU*(i+u)/TEETH, r) for i in range(TEETH) for u in paint]
        band = _ring_from_polar(bm, coords, Z_TOP-depth)
        _bridge(bm, rows[-1] if rows else rim, band)
        rows.append(band)
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.z - Z_TOP + .0004) > .000001:
            continue
        r = math.hypot(c.x, c.y)
        if .0909 < r < .0988:
            phase = TEETH * math.atan2(c.y, c.x) / TAU
            n = math.floor(phase)
            if abs(phase-n-.5) < .08 and .0922 < r < (.0974 if n%5 == 0 else .0944):
                f.material_index = 3 if n % TEETH == 0 else 2
            elif r < .0916 or r > .098:
                f.material_index = 2
            else:
                f.material_index = 1
    return rows[-1], [a for a, _ in coords]


def _build_ring_gear(mat, black, brass, blue):
    bm = bmesh.new()
    c = TOOTH_CHAMFER
    prof_c = _bore_profile(c)
    prof_0 = _bore_profile(0.0)
    ang = [a for a, _ in prof_c]

    b0 = _ring_from_polar(bm, prof_c, Z_COLLAR)
    b1 = _ring_from_polar(bm, prof_0, Z_COLLAR + c)
    b2 = _ring_from_polar(bm, prof_0, Z_TOP - c)
    b3 = _ring_from_polar(bm, prof_c, Z_TOP)
    _bridge(bm, b0, b1)
    _bridge(bm, b1, b2)
    _bridge(bm, b2, b3)

    zg = Z_TOP - 0.009
    fc_x, fc_z = R_RIM + FILLET, Z_FLANGE + FILLET
    fillet = []
    for k in range(1, 5):
        th = math.radians(-90.0 - 22.5 * k)
        fillet.append((fc_x + FILLET * math.cos(th), fc_z + FILLET * math.sin(th)))
    outer = [
        (0.092, Z_COLLAR),
        (R_FLANGE - EDGE, Z_COLLAR),
        (R_FLANGE, Z_COLLAR + EDGE),
        (R_FLANGE, Z_FLANGE - EDGE),
        (R_FLANGE - EDGE, Z_FLANGE),
        (R_RIM + FILLET, Z_FLANGE),
    ] + fillet + [
        (R_RIM, zg - 0.0012),
        (R_RIM - 0.0009, zg),
        (R_RIM, zg + 0.0012),
        (R_RIM, Z_TOP - EDGE),
        (R_RIM - EDGE, Z_TOP),
    ]
    rings = _revolve(bm, outer, N_AROUND)
    ang_o = [TAU * k / N_AROUND for k in range(N_AROUND)]
    # Extend each face radially beyond the tooth roots before changing
    # sampling density. This keeps the planar fans out of the involute.
    seat = _ring_from_polar(bm, [(a,.0885) for a in ang], Z_COLLAR)
    top = _ring_from_polar(bm, [(a,.0885) for a in ang], Z_TOP)
    _bridge(bm, b0, seat)
    _bridge(bm, b3, top)
    _zipper(bm, seat, ang, rings[0], ang_o)
    scale, angles = _pitch_scale(bm, rings[-1])
    _zipper(bm, top, ang, scale, angles)

    xy = [(r * math.cos(a), r * math.sin(a)) for a, r in prof_0]
    arc = [0.0]
    for i in range(1, len(xy)):
        arc.append(arc[-1] + math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1]))
    perim = arc[-1] + math.hypot(xy[0][0] - xy[-1][0], xy[0][1] - xy[-1][1])
    s_of = {}
    for ring in (b0, b1, b2, b3):
        for v, sv in zip(ring, arc):
            s_of[v] = sv
    ob = _finish_object(bm, f"{SLOT}_ring_gear_40t_m4", mat, 24.0, turned=(0.11, (s_of, perim)))
    for finish in (black, brass, blue):
        ob.data.materials.append(finish)
    return ob


def _build_collar(mat, steel, brass):
    bm = bmesh.new()
    e = EDGE
    rl = R_COLLAR_OUT - 0.010     # recessed reveal under the flange edge
    profile = [
        (R_COLLAR_IN + e, 0.0),
        (R_COLLAR_OUT - e, 0.0),
        (R_COLLAR_OUT, e),
        (R_COLLAR_OUT, 0.0055),
        (R_COLLAR_OUT - 0.0008, 0.0060),
        (R_COLLAR_OUT - 0.0008, 0.0070),
        (R_COLLAR_OUT, 0.0075),
        (R_COLLAR_OUT, Z_COLLAR - e),
        (R_COLLAR_OUT - e, Z_COLLAR),
        (rl + 0.0008, Z_COLLAR),
        (rl, Z_COLLAR - 0.0008),
        (rl - 0.0008, Z_COLLAR),
        (R_COLLAR_IN + e, Z_COLLAR),
        (R_COLLAR_IN, Z_COLLAR - e),
        (R_COLLAR_IN, e),
    ]
    _revolve(bm, profile, N_AROUND, closed=True)
    for f in bm.faces:
        p = f.calc_center_median()
        if p.z > .01445 and math.hypot(p.x, p.y) > .149:
            f.material_index = 1
        elif .006 < p.z < .007 and math.hypot(p.x, p.y) > .158:
            f.material_index = 2
    ob = _finish_object(bm, f"{SLOT}_mounting_collar", mat, 16.0, turned=(R_COLLAR_OUT, None))
    ob.data.materials.append(steel)
    ob.data.materials.append(brass)
    return ob


def _studs(name, mat_screw, mat_washer, count, radius, height, start, washer, cap):
    """Each size shares one washer mesh and one screw mesh across the circle."""
    a, b = bmesh.new(), bmesh.new()
    _washer(a, 0, 0, 0, *washer, n=48)
    _socket_head_screw(b, 0, 0, washer[2], *cap, n=48)
    w = _finish_object(a, f"{SLOT}_{name}_washer", mat_washer, 60.0)
    s = _finish_object(b, f"{SLOT}_{name}_socket", mat_screw, 60.0)
    for i in range(count):
        angle = TAU * (i+start)/count
        for master in (w, s):
            obj = master
            if i:
                obj = bpy.data.objects.new(master.name, master.data)
                bpy.context.collection.objects.link(obj)
            obj.location = (radius*math.cos(angle), radius*math.sin(angle), height)
            obj.rotation_euler.z = angle


def build_part():
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 1
    steel = load_material("machined_steel")
    brass = load_material("brushed_brass")
    black = load_material("oxide_black_steel")
    _build_collar(load_material("cast_iron_housing"), steel, brass)
    _build_ring_gear(steel, black, brass, load_material("anodized_aluminum_cobalt"))
    _studs("M10", black, brass, BOLT_COUNT, BOLT_CIRCLE, Z_FLANGE, .5,
           (.0105, .020, .002), (.016, .010, .008, .005))
    _studs("M8", black, brass, FOOT_COUNT, FOOT_CIRCLE, Z_COLLAR, 0,
           (.0084, .016, .0016), (.013, .008, .006, .004))


if __name__ == "__main__":
    build_part()
