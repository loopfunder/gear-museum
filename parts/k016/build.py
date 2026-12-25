"""Timing Pulley GT2 30T Flanged, by ~swarm-this-crew. CC0-1.0.

All dimensions are millimetres until finish() converts them to metres. The key
lies on local +X while modelling; place() turns the assembly so the key and the
second set screw both face the front.

Groove construction (2 mm pitch curvilinear form), in a frame whose origin sits
on the outside diameter at the groove centre line:
  - pitch diameter = 30 * 2 / pi; outside diameter = pitch - 2 * PLD
  - R_BASE closes the groove, 0.75 deep
  - each R_FLANK is centred on the outside diameter, FLANK_X past the centre
    line, so it meets R_BASE tangentially: hypot(0.4, 0.195) = 1.0 - 0.555
  - R_TIP rolls the flank into the land, tangent to both
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, tan, atan2, hypot, sqrt, acos, radians
from kit.lib.materials import load_material, apply_box_uv

TEETH = 30
PITCH = 2.0
PLD = 0.254
DEPTH = 0.75
R_BASE = 0.555
R_FLANK = 1.0
FLANK_X = 0.4
R_TIP = 0.15
R_OD = TEETH * PITCH / tau - PLD

Z_LOW = 1.9            # tooth face starts here
FACE = 7.0             # clears a 6 mm belt
Z_HIGH = Z_LOW + FACE
SHEET = 1.0            # flange thickness
R_HUB = 8.0
Z_HUB = 18.4
R_BORE = 4.0
KEY_HALF = 1.0         # 2 x 2 key
KEYWAY_R = 5.0         # floor of the hub keyway
SEAT_R = 2.8           # floor of the shaft keyseat
KEY_TOP = SEAT_R + 2.0
KEY_Z = (3.0, 22.0)
SHAFT_R = 3.99
SHAFT_Z = 26.0
FLAT_R = 3.7           # milled flat under the second screw
SCREW_Z = 14.2

COBALT = "anodized_aluminum_cobalt"
STEEL = "machined_steel"
CHROME = "hardened_chrome"
BRASS = "brushed_brass"
BLACK = "oxide_black_steel"


def place(p):
    """Local +X (key) to the front, local +Y (second screw) to the right."""
    x, y, z = p
    return (0.001 * y, -0.001 * x, 0.001 * z)


def finish(name, verts, faces, materials, indices=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([place(v) for v in verts], [], faces)
    for m in materials:
        me.materials.append(load_material(m))
    if indices:
        for poly, i in zip(me.polygons, indices):
            poly.material_index = i
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    shade(ob)
    return ob


def shade(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if not e.is_manifold or not e.is_contiguous:
            raise ValueError("Open edge in " + ob.name)
        e.smooth = e.calc_face_angle() < radians(32)
    bm.to_mesh(ob.data)
    bm.free()
    apply_box_uv(ob.data, scale=150)
    ob.data.update()


def subtract(ob, cutter):
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("Mill", "BOOLEAN")
    mod.solver = "EXACT"
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


# ---------------------------------------------------------------- outlines

def circle(r, n):
    return [(r * cos(tau * (i + .5) / n), r * sin(tau * (i + .5) / n)) for i in range(n)]


def groove():
    """Right half of one groove as (tangential, radial), centre line to land."""
    # Centre of the tip radius: R_FLANK + R_TIP from the flank centre and
    # R_OD - R_TIP from the pulley axis.
    fx, fy = -FLANK_X, R_OD
    ra, rb = R_OD - R_TIP, R_FLANK + R_TIP
    d = hypot(fx, fy)
    along = (ra * ra - rb * rb + d * d) / (2 * d)
    off = sqrt(ra * ra - along * along)
    ux, uy = fx / d, fy / d
    tx, ty = along * ux + off * uy, along * uy - off * ux

    base_y = R_OD - (DEPTH - R_BASE)
    meet = atan2(DEPTH - R_BASE, FLANK_X)      # base to flank tangency
    leave = atan2(fy - ty, tx - fx)            # flank to tip tangency
    pts = []
    for i in range(6):                         # base arc
        a = -pi / 2 + (pi / 2 - meet) * i / 5
        pts.append((R_BASE * cos(a), base_y + R_BASE * sin(a)))
    for i in range(1, 5):                      # flank arc
        a = meet + (leave - meet) * i / 4
        pts.append((fx + R_FLANK * cos(a), fy - R_FLANK * sin(a)))
    a0 = pi - leave
    a1 = atan2(ty, tx)
    for i in range(1, 6):                      # tip arc
        a = a0 + (a1 - a0) * i / 5
        pts.append((tx + R_TIP * cos(a), ty + R_TIP * sin(a)))
    return pts


def toothed():
    """Counter-clockwise (radius, angle) stations; a groove is centred on 0."""
    half = [(hypot(x, y), atan2(x, y)) for x, y in groove()]
    step = tau / TEETH
    edge = half[-1][1]
    one = [(r, -a) for r, a in reversed(half[1:])] + half
    one += [(R_OD, edge + (step - 2 * edge) * i / 4) for i in range(1, 4)]
    out = [(r, a + step * k) for k in range(TEETH) for r, a in one]
    cut = len(half) - 1                        # start on the groove centre
    return out[cut:] + [(r, a + tau) for r, a in out[:cut]]


def bore(r):
    """Bore outline with the keyway open on +X, counter-clockwise."""
    n = 80
    a = atan2(KEY_HALF, sqrt(r * r - KEY_HALF ** 2))
    pts = [(KEYWAY_R, KEY_HALF)]
    for i in range(n + 1):
        b = a + (tau - 2 * a) * i / n
        pts.append((r * cos(b), r * sin(b)))
    pts.append((KEYWAY_R, -KEY_HALF))
    return pts


# ------------------------------------------------------------------ solids

def skin(name, rings, finishes, materials):
    """Close a cycle of rings into one watertight solid.

    Rings of equal length join with quads. Otherwise the annulus between them is
    zipped by angle, which keeps the toothed outline exact.
    """
    verts, faces, index, spans = [], [], [], []
    for ring in rings:
        spans.append((len(verts), len(ring)))
        verts.extend(ring)
    for k in range(len(rings)):
        a, na = spans[k]
        b, nb = spans[(k + 1) % len(rings)]
        before = len(faces)
        if na == nb:
            for i in range(na):
                j = (i + 1) % na
                faces.append((a + i, a + j, b + j, b + i))
        else:
            pa = [atan2(v[1], v[0]) % tau for v in rings[k]]
            pb = [atan2(v[1], v[0]) % tau for v in rings[(k + 1) % len(rings)]]
            pa.append(pa[0] + tau)
            pb.append(pb[0] + tau)
            i = j = 0
            while i < na or j < nb:
                if j == nb or (i < na and pa[i + 1] <= pb[j + 1]):
                    faces.append((a + i, a + (i + 1) % na, b + j % nb))
                    i += 1
                else:
                    faces.append((a + i % na, b + (j + 1) % nb, b + j))
                    j += 1
        index += [finishes[k]] * (len(faces) - before)
    return finish(name, verts, faces, materials, index)


def turn(name, section, materials, n, axis=None, height=0.0):
    """Turn (radius, position, finish[, 'hex']) stations.

    With axis=None the part turns about Z. Otherwise it points out along the
    local axis (1, 0) or (0, 1) at the given height. A zero radius closes an
    end. The finish covers the band that reaches its station.
    """
    verts, faces, index, prev = [], [], [], None
    for st in section:
        r, t, color = st[:3]
        ring = []
        for i in range(n if r else 1):
            a = tau * (i + .5) / n
            q = r / cos((a + pi / 6) % (pi / 3) - pi / 6) if len(st) > 3 else r
            u, v = q * cos(a), q * sin(a)
            ring.append(len(verts))
            if axis is None:
                verts.append((u, v, t))
            else:
                ax, ay = axis
                verts.append((ax * t - ay * u, ay * t + ax * u, height + v))
        if prev:
            for i in range(n):
                f = [prev[i - 1], prev[i]] if len(prev) > 1 else [prev[0]]
                f += [ring[i], ring[i - 1]] if len(ring) > 1 else [ring[0]]
                faces.append(f)
                index.append(color)
        prev = ring
    return finish(name, verts, faces, materials, index)


def slab(name, outline, x0, x1, materials, bevel=0.0, color=0):
    """Extrude a (y, z) outline along local X, easing the far edge."""
    n = len(outline)
    cy = sum(p[0] for p in outline) / n
    layers = [(x0, 0.0), (x1 - bevel, 0.0)] + ([(x1, bevel)] if bevel else [])
    verts = []
    for x, inset in layers:
        for y, z in outline:
            # The key outline is a stadium: ease towards its spine.
            zs = min(max(z, KEY_Z[0] + KEY_HALF), KEY_Z[1] - KEY_HALF)
            d = hypot(y - cy, z - zs) or 1.0
            verts.append((x, y - inset * (y - cy) / d, z - inset * (z - zs) / d))
    faces = [list(range(n)), list(range(len(verts) - n, len(verts)))]
    for k in range(len(layers) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append([k * n + i, k * n + j, k * n + n + j, k * n + n + i])
    return finish(name, verts, faces, materials, [color] * len(faces))


def stadium(half):
    lo, hi = KEY_Z[0] + KEY_HALF, KEY_Z[1] - KEY_HALF
    pts = [(half * cos(pi * i / 16), hi + half * sin(pi * i / 16)) for i in range(17)]
    return pts + [(-half * cos(pi * i / 16), lo - half * sin(pi * i / 16)) for i in range(17)]


# ------------------------------------------------------------------- parts

def pulley():
    teeth = toothed()
    n = 144

    def cog(z, r=None):
        return [((r or q) * cos(a), (r or q) * sin(a), z) for q, a in teeth]

    def hub(r, z):
        return [(x, y, z) for x, y in circle(r, n)]

    def hole(r, z):
        return [(x, y, z) for x, y in bore(r)]

    low, high = Z_LOW - SHEET, Z_HIGH + SHEET
    # Finish 0 is anodised, finish 1 is metal cut after anodising.
    path = [
        (hub(7.6, 0), 1), (hub(R_HUB, .4), 0),
        (hub(R_HUB, low - .42), 1), (hub(R_HUB + .2, low - .3), 1),
        (hub(R_HUB + .2, low - .1), 1), (hub(R_HUB, low), 0),
        (hub(R_HUB, Z_LOW), 0), (cog(Z_LOW, 8.3), 0),
        (cog(Z_LOW), 0), (cog(Z_HIGH), 0), (cog(Z_HIGH, 8.3), 0),
        (hub(R_HUB, Z_HIGH), 0), (hub(R_HUB, high), 1),
        (hub(R_HUB + .2, high + .1), 1), (hub(R_HUB + .2, high + .3), 1),
        (hub(R_HUB, high + .42), 0), (hub(R_HUB, Z_HUB - .5), 1),
        (hub(R_HUB - .5, Z_HUB), 1), (hole(R_BORE + .3, Z_HUB), 1),
        (hole(R_BORE, Z_HUB - .3), 1), (hole(R_BORE, .3), 1),
        (hole(R_BORE + .3, 0), 1),
    ]
    mats = [COBALT, STEEL]
    ob = skin("k016_pulley_body", [p[0] for p in path], [p[1] for p in path], mats)
    # Tapped holes with a countersunk mouth: one over the key, one at 90 degrees.
    for axis in ((1, 0), (0, 1)):
        subtract(ob, turn("drill", [(0, 2, 1), (1.55, 2, 1), (1.55, 7.6, 1),
                                    (2.25, 8.3, 1), (0, 8.3, 1)], mats, 48, axis, SCREW_Z))
    # Timing dot on the hub face, over the groove opposite the key.
    dot = turn("dot", [(0, Z_HUB - .45, 1), (.75, Z_HUB + .3, 1), (0, Z_HUB + .3, 1)], mats, 32)
    for v in dot.data.vertices:
        v.co.y += .001 * 6.0
    subtract(ob, dot)
    shade(ob)


def flange(label, z, side):
    """Pressed sheet ring: flat against the teeth, then flared off the belt."""
    lean = radians(22)
    bend = 1.5
    line = [(R_HUB, .5 * SHEET, 0.0), (9.75, .5 * SHEET, 0.0)]
    for i in range(1, 6):
        a = lean * i / 5
        line.append((9.75 + bend * sin(a), .5 * SHEET + bend * (1 - cos(a)), a))
    r, h, _ = line[-1]
    line.append((r + .8 * cos(lean), h + .8 * sin(lean), lean))
    t = SHEET / 2
    inner = [(r + t * sin(a), h - t * cos(a)) for r, h, a in line]
    outer = [(r - t * sin(a), h + t * cos(a)) for r, h, a in line]
    r, h, _ = line[-1]
    lip = [(r + t * cos(lean + b), h + t * sin(lean + b))
           for b in (-pi / 2 + pi * i / 8 for i in range(1, 8))]
    section = inner + lip + outer[::-1]
    rings = [[(x, y, z + side * h) for x, y in circle(r, 160)] for r, h in section]
    skin("k016_flange_" + label, rings, [0] * len(rings), [STEEL])


def shaft():
    mats = [CHROME, STEEL]
    ob = turn("k016_shaft", [
        (0, 0, 1), (SHAFT_R - .4, 0, 1), (SHAFT_R, .4, 1),
        (SHAFT_R, SHAFT_Z - .5, 0), (SHAFT_R - .5, SHAFT_Z, 1),
        (1.1, SHAFT_Z, 1), (.5, SHAFT_Z - 1.04, 1), (.5, SHAFT_Z - 1.9, 1),
        (0, SHAFT_Z - 2.2, 1)], mats, 128)
    subtract(ob, slab("keyseat", stadium(KEY_HALF), SEAT_R, 6, mats, 0, 1))
    # Flat for the cup point of the second screw.
    vs = [(x, y, z) for x in (-3, 3) for y in (FLAT_R, 6)
          for z in (SCREW_Z - 2.2, SCREW_Z + 2.2)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    subtract(ob, finish("flat", vs, fs, mats, [1] * 6))
    shade(ob)


def set_screw(label, axis, tip, length):
    """M3 cup-point set screw, 1.5 mm hexagon socket."""
    top = tip + length
    turn("k016_set_screw_" + label, [
        (0, tip + .35, 0), (.7, tip, 0), (1.05, tip, 0), (1.5, tip + .45, 0),
        (1.5, top - .25, 0), (1.25, top, 0), (.75, top, 0, "hex"),
        (.75, top - 1.4, 0, "hex"), (0, top - 1.7, 0)], [BLACK], 72, axis, SCREW_Z)


def build_part():
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 1
    pulley()
    flange("lower", Z_LOW, -1)
    flange("upper", Z_HIGH, 1)
    shaft()
    slab("k016_key", stadium(KEY_HALF - .01), SEAT_R, KEY_TOP, [BRASS], .15)
    set_screw("on_key", (1, 0), KEY_TOP, 3.0)
    set_screw("on_flat", (0, 1), FLAT_R, 4.0)
