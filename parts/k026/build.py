"""A Tr16×4 demonstration slide with a cutaway spring pocket.

All geometry uses millimetres. Both the male and female threads are swept
at a 4 mm lead, with 15° flanks and parallel lands. They are cut to length
in axial coordinates, so the runouts and the visible end faces close cleanly.
This is an animated teaching model, not a dimensioned manufacturing drawing.
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, tan, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

IRON = "cast_iron_housing"
BRASS = "brushed_brass"
STEEL = "machined_steel"
BLACK = IRON
BLUE = "anodized_aluminum_cobalt"
BRONZE = "phosphor_bronze"


def polar(r, a):
    return (r * cos(a), r * sin(a))


def circle(r, n=36, start=0):
    return [polar(r, start + tau*i/n) for i in range(n)]


def round_rect(w, h, r, steps=5):
    pts = []
    for i, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        for j in range(steps+1):
            x, y = polar(r, pi/2 * (i + j/steps))
            pts.append((sx*(w*.5-r) + x, sy*(h*.5-r) + y))
    return pts


def rotate(path, angle):
    c, s = cos(angle), sin(angle)
    return [(c*x - s*y, s*x + c*y) for x, y in path]


def inset(path, b):
    """Constant-width, mitered edge break on a CCW polygon."""
    def normal(a, c):
        dx, dy = c[0]-a[0], c[1]-a[1]
        d = sqrt(dx*dx+dy*dy)
        return (-dy/d, dx/d)
    result = []
    for i, p in enumerate(path):
        u = normal(path[i-1], p)
        v = normal(p, path[(i+1) % len(path)])
        f = b / (1 + u[0]*v[0] + u[1]*v[1])
        result.append((p[0]+(u[0]+v[0])*f, p[1]+(u[1]+v[1])*f))
    return result


class Casting:
    """One rigid group, keeping the number of glTF nodes and draw calls low."""
    def __init__(self, name, origin=(0, 0, 0)):
        self.name = name
        self.origin = origin
        self.verts, self.faces, self.slots, self.finishes = [], [], [], []
        self.plane()

    def plane(self, axis="Z", offset=(0, 0, 0)):
        self.axis, self.offset = axis, offset
        return self

    def point(self, x, y, z):
        if self.axis == "F":
            x, y, z = x, -z, y
        elif self.axis == "X":
            x, y, z = z, x, y
        elif self.axis == "-X":
            x, y, z = -z, -x, y
        v = tuple(round((a + b - c) * 0.001, 9)
                  for a, b, c in zip((x, y, z), self.offset, self.origin))
        self.verts.append(v)
        return len(self.verts)-1

    def face(self, mat, indices):
        self.faces.append(indices)
        if mat not in self.finishes:
            self.finishes.append(mat)
        self.slots.append(self.finishes.index(mat))

    def stitch(self, mat, a, b):
        for i in range(len(a)):
            self.face(mat, [a[i-1], a[i], b[i], b[i-1]])

    def stamp(self, mat, outline, u, v, low, high, bevel=0, hole=None):
        """Cut a profile, optionally with a concentric through bore."""
        def layer(path, w):
            return [self.point(u+x, v+y, w) for x, y in path]
        def shell(path, amount):
            if not bevel:
                lo, hi = layer(path, low), layer(path, high)
                self.stitch(mat, lo, hi)
                return lo, hi
            shrunk = inset(path, amount)
            a = layer(shrunk, low)
            b = layer(path, low + bevel)
            c = layer(path, high - bevel)
            d = layer(shrunk, high)
            self.stitch(mat, a, b)
            self.stitch(mat, b, c)
            self.stitch(mat, c, d)
            return a, d

        if hole:
            # Subdivide long tangent spans to preserve the bore wall across
            # the rounded rectangle's straight sides when triangulating.
            dense = []
            for (x, y), (a, b) in zip(outline, outline[1:]+outline[:1]):
                count = 6 if (x-a)**2 + (y-b)**2 > 5 else 1
                dense.extend((x+(a-x)*i/count, y+(b-y)*i/count) for i in range(count))
            outline = dense
        lo, hi = shell(outline, bevel)
        if hole:
            # Keep the bore round regardless of how widely spaced the outer
            # vertices happen to be. Merge a radial sweep of the two loops.
            bore = circle(hole, 24)
            a, b = shell(bore, -bevel)
            for outer, inner, path in ((lo, a, inset(outline, bevel)), (hi, b, inset(outline, bevel))):
                start = min(range(len(path)), key=lambda k: atan2(path[k][1], path[k][0]) % tau)
                ring = outer[start:] + outer[:start]
                angles = [atan2(y, x) % tau for x, y in path[start:] + path[:start]]
                i = j = 0
                m, n = len(ring), len(inner)
                while i < m or j < n:
                    if j == n or (i < m and angles[i] < tau*j/n):
                        self.face(mat, [ring[i-1], ring[i], inner[j-1]])
                        i += 1
                    else:
                        self.face(mat, [inner[j], inner[j-1], ring[i-1]])
                        j += 1
        else:
            self.face(mat, lo[::-1])
            self.face(mat, hi)

    def plate(self, mat, u, v, w, h, low, high, r, bevel=0, n=5):
        self.stamp(mat, round_rect(w, h, r, n), u, v, low, high, bevel)

    def turn(self, mat, u, v, section, n=40):
        """Revolve a closed axial section. A zero radius becomes a single pole."""
        rows = []
        for r, z in section:
            if r == 0:
                rows.append([self.point(u, v, z)])
            else:
                rows.append([self.point(u+x, v+y, z) for x, y in circle(r, n)])
        for a, b in zip(rows[-1:] + rows[:-1], rows):
            if len(a) == len(b) == 1:
                continue
            if len(a) == 1:
                for j in range(n):
                    self.face(mat, [a[0], b[j], b[j-1]])
            elif len(b) == 1:
                for j in range(n):
                    self.face(mat, [b[0], a[j-1], a[j]])
            else:
                self.stitch(mat, a, b)

    def sleeve(self, mat, u, v, bore, r, low, high, b=.18, n=24):
        self.turn(mat, u, v, [(bore, low), (r-b, low), (r, low+b),
                             (r, high-b), (r-b, high), (bore, high)], n)

    def screw(self, u, v, z, r, mat=STEEL, depth=1):
        """Button head, conical edge break and recessed black hex socket."""
        h = r * .63 * depth
        n = 24 if r > 2.7 else 12
        rows = []
        for size, level in [(.89, 0), (1, .22), (1, .60), (.8, 1), (.42, 1), (.42, .38)]:
            if size == .42:
                p = circle(size*r, 6)
                path = [((x*(n//6-j)+x1*j)/(n//6), (y*(n//6-j)+y1*j)/(n//6))
                        for (x, y), (x1, y1) in zip(p, p[1:]+p[:1]) for j in range(n//6)]
            else:
                path = circle(size*r, n)
            rows.append([self.point(u+x, v+y, z+level*h) for x, y in path])
        for i in range(1, len(rows)):
            self.stitch(BLACK if i == 5 else mat, rows[i-1], rows[i])
        self.face(mat, rows[0][::-1])
        self.face(BLACK, rows[-1])

    def finish(self):
        obj = bpy.data.objects.new(self.name, None)
        bpy.context.collection.objects.link(obj)
        obj.location = tuple(x * .001 for x in self.origin)
        CASTINGS.append((self, obj))
        return obj

    def mesh(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.verts, [], self.faces)
        for m in self.finishes:
            mesh.materials.append(load_material(m))
        for f, i in zip(mesh.polygons, self.slots):
            f.material_index = i
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        if not all(e.is_manifold and e.is_contiguous for e in bm.edges):
            raise ValueError("Open or reversed edge in " + self.name)
        if not all(f.calc_area() > 1.e-13 for f in bm.faces):
            raise ValueError("Degenerate face in " + self.name)
        for f in bm.faces:
            f.smooth = True
        for e in bm.edges:
            e.smooth = e.calc_face_angle() < radians(49)
        bm.to_mesh(mesh)
        bm.free()
        apply_box_uv(mesh, scale=75)
        mesh.update()
        return mesh

    def components(self):
        """Separate sealed shells by their common vertex indices."""
        labels = list(range(len(self.verts)))
        def root(i):
            while labels[i] != i:
                i = labels[i]
            return i
        for face in self.faces:
            label = root(face[0])
            for ix in face[1:]:
                labels[root(ix)] = label
        groups = {}
        for face, m in zip(self.faces, self.slots):
            groups.setdefault(root(face[0]), []).append((face, self.finishes[m]))
        for shell in groups.values():
            ids = sorted({i for face, m in shell for i in face})
            verts = [self.verts[i] for i in ids]
            remap = {k:i for i,k in enumerate(ids)}
            faces = tuple((tuple(remap[i] for i in face), mat) for face, mat in shell)
            yield verts, faces


CASTINGS = []


def link_components():
    """Link repeated machined parts instead of storing duplicate glTF buffers."""
    shared = {}
    unique = {}
    for cast, root in CASTINGS:
        unique[root] = Casting(cast.name+"_body")
        for vs, fs in cast.components():
            origin = vs[0]
            shape = tuple(tuple(round(u-v, 7) for u,v in zip(p, origin)) for p in vs)
            shared.setdefault((shape, fs), []).append((root, origin, vs))
    for i, ((shape, fs), instances) in enumerate(shared.items()):
        if len(instances) == 1 or len(shape) < 40:
            for root, origin, vs in instances:
                body = unique[root]
                start = len(body.verts)
                body.verts.extend(vs)
                for face, mat in fs:
                    body.face(mat, [k+start for k in face])
            continue
        name = instances[0][0].name.split("_")[0]+"_linked_"+str(i)
        repeated = Casting(name)
        repeated.verts = instances[0][2]
        for face, mat in fs:
            repeated.face(mat, face)
        mesh = repeated.mesh()
        for j, (root, origin, vs) in enumerate(instances):
            obj = bpy.data.objects.new(name+"_"+str(j), mesh)
            bpy.context.collection.objects.link(obj)
            obj.parent = root
            obj.location = tuple(u-v for u,v in zip(origin, instances[0][1]))
    for root, body in unique.items():
        if not body.verts:
            continue
        obj = bpy.data.objects.new(body.name, body.mesh())
        bpy.context.collection.objects.link(obj)
        obj.parent = root
    CASTINGS.clear()


def animate(obj, samples, prop="rotation_euler"):
    for frame, value in samples:
        if prop == "rotation_euler":
            obj.rotation_euler = value
        else:
            obj.location = value
        obj.keyframe_insert(data_path=prop, frame=frame)
    for layer in obj.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    for key in curve.keyframe_points:
                        key.interpolation = "LINEAR"



LEAD = 4.0
AXIS = (0, 0, 36)
MID = -7.0


def thread(g, low, high, internal=False, shift=0):
    """Sweep one continuous trapezoid and clip the two ends to square shoulders."""
    mat = BRONZE if internal else STEEL
    root, crest = (6.0, 8.25) if internal else (5.75, 8.0)
    slope = tan(radians(15))
    clearance = .11 if internal else 0
    flank = lambda r: LEAD/4 + (7-r)*slope + clearance
    half = [(flank(root), root), (flank(crest-.085), crest-.085),
            (flank(crest)-.10, crest)]
    profile = [(-u,r) for u,r in half] + list(reversed(half))
    profile.append((profile[0][0]+LEAD, root))
    points = {}
    cut = {low: {}, high: {}}
    n = 32

    def clip(face, bound, sign):
        result = []
        for a, b in zip(face[-1:]+face[:-1], face):
            inside_a = sign*(a[0]-bound) >= 0
            inside_b = sign*(b[0]-bound) >= 0
            if inside_a != inside_b:
                t = (bound-a[0])/(b[0]-a[0])
                result.append((bound, a[1]+(b[1]-a[1])*t, a[2]+(b[2]-a[2])*t))
            if inside_b:
                result.append(b)
        return result

    def vertex(p):
        x, r, theta = p
        a = tau*(theta % n)/n
        u, v = polar(r, a)
        key = tuple(round(c, 6) for c in (u, v, x))
        if key not in points:
            points[key] = g.point(*key)
        vi = points[key]
        if x in cut:
            cut[x][vi] = a
        return vi

    for j in range(int(low//LEAD)-2, int(high//LEAD)+2):
        for i in range(n):
            x0 = LEAD*(j+i/n)+shift
            x1 = x0+LEAD/n
            for (a,r), (b,s) in zip(profile,profile[1:]):
                quad = [(x0+a,r,i), (x0+b,s,i), (x1+b,s,i+1), (x1+a,r,i+1)]
                clipped = clip(clip(quad, low, 1), high, -1)
                if len(clipped)>=3:
                    g.face(mat, [vertex(p) for p in clipped])

    ends = []
    for x in (low, high):
        rim = sorted(cut[x], key=cut[x].get)
        if internal:
            wall = [g.point(*polar(10.5, tau*i/n), x) for i in range(n)]
            for j, k in enumerate(rim):
                a, b = cut[x][k], cut[x][rim[(j+1)%len(rim)]]
                i = int(a*n/tau + 1.e-6) % n
                end = int(b*n/tau + 1.e-6) % n
                face = [k, rim[(j+1) % len(rim)]]
                if end != i:
                    face.append(wall[end])
                face.append(wall[i])
                g.face(mat, face)
            ends.append(wall)
        else:
            pole = g.point(0, 0, x)
            for j in range(len(rim)):
                g.face(mat, [pole, rim[j-1], rim[j]])
    if internal:
        g.stitch(mat, *ends)


def housing(a, mat, centre, width, radius, bore, floor):
    a.plane("X", AXIS)
    height = AXIS[2]-floor
    outline = [polar(radius, pi*j/32) for j in range(33)]
    outline += [(-radius, -height*.52), (-radius-1.2, -height),
                (radius+1.2, -height), (radius, -height*.52)]
    a.stamp(mat, outline, 0, 0, centre-width/2, centre+width/2, .46, bore)


def frame():
    a = Casting("k026_pillow_bed")
    a.plate(BLACK, -6, 0, 138, 58, 0, 1.8, 5, .45, 8)
    a.plate(IRON, -6, 0, 142, 62, 1.8, 7.2, 6.5, .82, 8)
    a.plate(STEEL, -6, 0, 139, 59, 7.2, 8, 5, .18, 8)
    a.plate(BLACK, MID, 0, 96, 32, 8, 10.5, 2.1, .5)
    a.plate(STEEL, MID, 0, 94, 25, 10.5, 14, 2, .52)
    for side in (-1, 1):
        a.plate(BRONZE, MID, side*20.5, 90, 2, 8, 8.55, .87, .18)
        for x in (-70, 57):
            a.sleeve(BLACK, x, side*24, 0, 3.65, 8, 8.9, .14)
            a.screw(x, side*24, 8.9, 2.75)
    for x in (-63, 49):
        a.plane()
        a.plate(IRON, x, 0, 15.6, 45, 8, 11.7, 3.6, .55)
        for y in (-18.8, 18.8):
            a.screw(x, y, 11.7, 2.8)
        housing(a, BLUE, x, 10, 13, 8.25, 11.7)
        a.turn(BRASS, 0, 0, [(4.56, x-6), (9.8, x-6), (10, x-5.8),
             (10, x-5), (8.25, x-5), (8.25, x+5), (10, x+5),
             (10, x+5.8), (9.8, x+6), (4.56, x+6)], 24)
        for y in (-10.4, 10.4):
            a.screw(y, -17, x+5, 1.67)
        # Small capped oilers on both end bearings.
        a.plane()
        a.sleeve(BRONZE, x, 0, 0, 2.1, 48.6, 50.4, .23)
        a.sleeve(BRASS, x, 0, 0, 2.75, 50.4, 52.3, .39, 18)
    a.plane()
    a.plate(IRON, MID, -25.6, 88, 5.9, 8, 10.6, 1.75, .27)
    a.plate(BLACK, MID, -25.6, 85, 5.2, 10.6, 11.3, 1.62, .18)
    for j in range(-10, 11):
        h = 3.65 if j%2 == 0 else 2.1
        a.plate(BRASS if j == 0 else STEEL, MID+j*4, -23.82-h/2,
                .51, h, 11.3, 11.6, .15, .06, 2)
    return a.finish()


def spindle():
    g = Casting("k026_tr16x4_right_hand", AXIS)
    g.plane("X", AXIS)
    thread(g, -54, 40)
    g.sleeve(STEEL, 0, 0, 0, 4.5, -73, -54, .19, 36)
    g.sleeve(STEEL, 0, 0, 0, 4.5, 40, 72, .19, 36)
    for x in (-71, -57, 42, 55):
        g.sleeve(BLACK, 0, 0, 4.5, 7.25, x, x+2, .23, 36)
    # Positive index mark and a narrow broken edge on the handwheel.
    g.sleeve(STEEL, 0, 0, 4.5, 9, 57, 60, .39, 36)
    rim = [polar(r, tau*(i+offset)/40) for i in range(40)
           for r,offset in ((16.55, -.5), (17.3, -.19), (17.3, .19))]
    g.stamp(BLUE, rim, 0, 0, 60, 69, .36, 4.5)
    g.sleeve(BRASS, 0, 0, 13.5, 15.5, 69, 70, .2, 64)
    g.sleeve(BLACK, 0, 0, 4.5, 13, 69, 70.6, .34, 64)
    g.sleeve(BRONZE, 0, 0, 4.5, 7, 70.6, 72, .27, 32)
    for i in range(12):
        angle = tau*i/12
        pin = [(7.8 if i==0 else 10.3,-.39), (12.3, -.39),
               (12.3,.39), (7.8 if i==0 else 10.3,.39)]
        g.stamp(BRASS if i == 0 else STEEL, rotate(pin,angle), 0, 0, 70.6, 70.92, .09)
    g.screw(0,0,72,5.1)
    g.plane("-X", AXIS)
    g.screw(0, 0, 73, 3.68, BRASS)
    return g.finish()


def spring(g):
    # Four turns of steel wire. End coils sit on the opposing flange faces.
    prev = None
    for i in range(129):
        theta = tau*i/32
        ring = []
        for dr, dx in circle(.65, 12):
            u,v = polar(10.65+dr, theta)
            ring.append(g.point(u, v, MID-4.35+8.70*i/128+dx))
        if prev:
            g.stitch(STEEL, prev, ring)
        else:
            g.face(STEEL, ring)
        prev = ring
    g.face(STEEL, prev)


def traveller():
    g = Casting("k026_preloaded_bronze_pair")
    g.plate(BLUE, MID, 0, 34, 37, 14, 17, 3.2, .49)
    for sign in (-1, 1):
        g.plate(BLUE, MID, sign*15.4, 32.8, 5.8, 11, 14, 1.65, .36)
        for dx in (-12, 12):
            g.screw(MID+dx, sign*16.1, 17, 1.7)
        cx = MID + sign*10
        housing(g, IRON, cx, 4, 13.6, 10.5, 17)
        thread(g, cx-5, cx+5, True, .042*sign)
        for edge in (-1, 1):
            x0 = cx+edge*3.5
            g.sleeve(BRASS if edge==-sign else BRONZE, 0, 0, 10.5, 14.65,
                     x0-1.50, x0+1.50, .41, 32)
        for y in (-12.75, 12.75):
            g.sleeve(STEEL, y, 0, 0, .80, cx-5, cx+5, .11, 12)
        # Mirrored socket heads on both exposed flange faces.
        for side in (1, -1):
            g.plane("X" if side > 0 else "-X", AXIS)
            for i in range(6):
                u,v = polar(12.5, tau*i/6+pi/6)
                g.screw(u, v, side*cx+5, 1.22, BLACK)
        g.plane()
    g.plane("X", AXIS)
    for y in (-12.75, 12.75):
        g.sleeve(STEEL, y, 0, 0, .80, MID-5, MID+5, .11, 12)
    spring(g)
    g.plane()
    g.stamp(BRASS, [(-3,-17), (-3,-21), (0,-25), (3,-21), (3,-17)],
            MID, 0, 17, 18.3, .20)
    g.screw(MID, -19.5, 18.3, 1.28)
    return g.finish()


def build_part():
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 0, 384
    scene.render.fps = 24
    frame()
    shaft = spindle()
    nut = traveller()
    samples = [(i, 16*sin(tau*i/384)) for i in range(385)]
    animate(shaft, [(f, (-tau*x/LEAD, 0, 0)) for f,x in samples])
    animate(nut, [(f, (x*.001,0,0)) for f,x in samples], "location")
    link_components()
    scene.frame_set(0)
