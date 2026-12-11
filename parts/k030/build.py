"""Four-arbor 18:1 teaching model. All dimensions below are in millimetres.

The camera looks from -Y. Each successive mesh sits one station nearer the
viewer. Each wheel is clocked on its arbor to mate at the pitch point in
the inclined line of centres. The phase and the travel both come from the
same tooth counts. One animation loop is one full turn of the output.
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, tan, sqrt, atan2, acos, radians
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


def tooth_path(teeth, module, phase, pressure=20):
    """Sample both sides of a full-depth involute; ease the root below the base."""
    alpha = radians(pressure)
    rp = teeth*module/2
    rb, root, tip = rp*cos(alpha), rp-1.25*module, rp+module
    pitch_half = pi/(2*teeth) - .028*module/rp
    def half_width(r):
        a = acos(min(1, rb/r))
        return pitch_half + (tan(alpha)-alpha) - (tan(a)-a)
    start = max(root+.16*module, rb)
    flank = [(root, half_width(start)+.17*module/rp)]
    for i in range(4):
        r = start + (tip-start)*(i/3)
        flank.append((r, half_width(r)))
    path = []
    for i in range(teeth):
        a = phase+i*tau/teeth
        path += [polar(r, a-t) for r, t in flank]
        path += [polar(r, a+t) for r, t in reversed(flank)]
    return path


def _rim(group, mat, teeth, module, phase, low, high, bore, pressure=20):
    """Hobbed teeth with bevelled ends and a light, separately sampled bore."""
    path = tooth_path(teeth, module, phase, pressure)
    b = .085*module
    broken = inset(path, b)
    outer = [[group.point(x, y, z) for x, y in outline] for outline, z in
             [(broken, low), (path, low+b), (path, high-b), (broken, high)]]
    for a, c in zip(outer, outer[1:]):
        group.stitch(mat, a, c)
    # Two samples of the bore per tooth. The flat shoulders join this lighter
    # loop without allocating a redundant vertex for every involute sample.
    n = len(path)
    ref = [polar(bore, atan2(y, x)) for x, y in path[::5]]
    inner = [[group.point(x, y, z) for x, y in ref] for z in (low, high)]
    group.stitch(mat, inner[1], inner[0])
    for row, inside in zip((outer[0], outer[3]), inner):
        for i in range(0, n, 5):
            group.face(mat, [row[(i+j)%n] for j in range(6)] +
                       [inside[(i//5+1) % (n//5)], inside[i//5]])


def spider(group, mat, hub, bore, z, count, arm, phase=0):
    """Swept, tapered webs meeting both the turned boss and the inner rim."""
    span = bore-hub
    for i in range(count):
        a = phase + tau*i/count
        def edge(side, j):
            t = j/6
            r = hub - .7 + t*(span+1.4)
            w = (1.27-.46*t + .36*(2*t-1)**4) * arm/2
            return polar(r, a + .34*t*t + side*w/r)
        path = [edge(-1,j) for j in range(7)] + [edge(1,j) for j in range(6,-1,-1)]
        group.stamp(mat, path, 0, 0, z-1.38, z+1.38, .23)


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


def plaque(frame):
    # Cast brass bezel, oxide enamel face, raised machined ratio numerals.
    frame.plane("F")
    frame.plate(BRASS, 0, 5, 36, 7, 30, 30.85, 1.45, .17)
    frame.plate(BLACK, 0, 5, 34.8, 5.8, 30.85, 31.05, 1.1, .07)
    for dx in (-15.4, 15.4):
        frame.screw(dx, 5, 31.05, .78, BRASS)
    def segment(x, y, w, h):
        frame.plate(BRASS, x, y+5, w, h, 31.05, 31.24, .11, .04, 2)
    for cx in (-6, 6):
        segment(cx, 0, .58, 4.1)
        segment(cx-.49, 1.60, .42, .62)
        segment(cx, -1.84, 2.14, .44)
    for y in (-1.79, 0, 1.79):
        segment(-1.72, y, 2.72, .44)
    for y in (-.9, .9):
        for x in (-2.98, -.46):
            segment(x, y, .48, 1.36)
        segment(2.06, y, .63, .63)


def bed(centres):
    a = Casting("k030_open_frame")
    a.plate(IRON, 0, 0, 148, 60, 1.3, 9, 6, 1.0, 8)
    a.plate(BLACK, 0, 0, 142, 55, 0, 1.3, 5, .40)
    a.plate(BLUE, 0, 0, 146, 58, 9, 10.3, 5, .42, 8)
    a.plate(IRON, 0, 0, 143, 55, 10.3, 11, 4, .24)
    for x in (-66, 66):
        for y in (-22, 22):
            a.sleeve(BRASS, x, y, 0, 3.3, 11, 11.58, .12, 24)
            a.screw(x, y, 11.58, 2.6)
    for y in (-23, -18, -13):
        a.plate(BLACK, 0, y, 112, 2.6, 11, 11.42, 1.2, .18)
    plaque(a)
    for i, (x, z) in enumerate(centres):
        a.plane()
        a.plate(IRON, x, 15, 23, 25, 11, 13.4, 2.7, .48)
        for sy in (5.5, 24.5):
            for sx in (-7.4, 7.4):
                a.sleeve(STEEL, x+sx, sy, 0, 1.85, 13.4, 14.65, .17, 6)
        a.plane("F", (x, 0, z))
        h = z-13.4
        # The casting has a circular cap, a splayed foot and a real bore.
        outer = [polar(9.25, pi*j/24) for j in range(25)]
        outer += [(-9.25, -2), (-8.2, -.37*h), (-10.1, -h),
                  (0, -h), (10.1, -h), (8.2, -.37*h), (9.25, -2)]
        a.stamp(IRON, outer, 0, 0, -21.5, -8.5, .44, 6.25)
        if h > 16:
            for y in (-22.1, -8.5):
                a.plate(BLUE, 0, -(h+7)*.5, 11.4, h-11, y, y+.60, 2, .18)
                for sx in (-3.65, 0, 3.65):
                    off = y-.4 if y < -20 else y+.6
                    a.plate(IRON, sx, -(h+7)*.5, 1.28, h-14, off, off+.4, .46, .12, 3)
        a.turn(BRASS, 0, 0, [(3.05, -22.65), (7.45, -22.65), (7.7, -22.4),
                (7.7, -21.5), (6.25, -21.5), (6.25, -8.5), (7.7, -8.5),
                (7.7, -7.6), (7.45, -7.35), (3.05, -7.35)], 24)
        # Front neck housing reaches up to the first gear on each arbor.
        reach = [-3.5, -3.5, 4.5, 12.5][i]
        a.sleeve(IRON, 0, 0, 3.05, 5.75, -7.35, reach-.5, .32)
        a.sleeve(BRONZE, 0, 0, 3.05, 5.4, reach-.5, reach, .10)
    a.finish()


def wheel(g, n, angle, z):
    pinion = n <= 20
    bore = 4.9 if pinion else (15 if n == 40 else 21)
    _rim(g, STEEL if pinion else BRASS, n, 1, angle, z-2.7, z+2.7, bore)
    if pinion:
        g.sleeve(BRONZE, 0, 0, 3, bore, z-2.9, z+2.9, .21)
        return
    hub = 6.1 if n == 40 else 7.3
    count = 5 if n == 40 else 6
    g.sleeve(BRASS, 0, 0, 3, hub, z-2.9, z+2.9, .33, 30)
    spider(g, BRASS, hub, bore, z, count, 2.6, angle)
    g.sleeve(BRONZE, 0, 0, bore+.48, bore+1.10, z+2.7, z+2.88, .05, 48)
    for k in range(count):
        x, y = polar(bore+2.14, angle+.34+tau*k/count)
        g.sleeve(BLUE if k == 0 else BRONZE, x, y, 0, .88,
                 z+2.7, z+2.95, .065, 12)


def handwheel(g):
    # A stack of interrupted grip flutes, with a single contrasting index.
    g.sleeve(STEEL, 0, 0, 3, 5.5, 3.3, 11, .30)

    grip = [polar(r, tau*(j+f)/40) for j in range(40)
            for r, f in [(11.53, -.50), (12.1, -.21), (12.1, .21)]]
    g.stamp(BLUE, grip, 0, 0, 11, 15.4, .18, 3)
    g.plate(BRASS, 10.97, 0, 1.15, .65, 15.4, 15.76, .24, .12, 2)
    g.sleeve(BRASS, 0, 0, 9, 10.3, 15.4, 15.94, .17, 40)
    g.sleeve(BLACK, 0, 0, 3, 8.6, 15.4, 15.85, .14)
    g.plate(BRASS, 6, 0, 4.5, 1, 15.85, 16.15, .4, .11)
    g.screw(0, 0, 15.85, 3.7, STEEL)


def build_part():
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 0, 576
    scene.render.fps = 24
    pairs = [(20, 40), (18, 54), (18, 54)]
    centres = [(-52, 26)]
    angles, revolutions = [], [18]
    for (pinion, gear), rise in zip(pairs, (13, 16, 16)):
        span = (pinion+gear)/2
        run = sqrt(span**2-rise**2)
        x, z = centres[-1]
        centres.append((x+run, z+rise))
        angles.append(atan2(rise, run))
        revolutions.append(-revolutions[-1]*pinion/gear)
    bed(centres)
    for i, ((x, z), turns) in enumerate(zip(centres, revolutions)):
        g = Casting("k030_arbor_" + str(i+1), (x, 0, z))
        g.plane("F", (x, 0, z))
        end = (15.85, 11.4, 19.4, 19.4)[i]
        g.sleeve(STEEL, 0, 0, 0, 3, -24.5, end, .28)
        g.sleeve(BLACK, 0, 0, 3, 4.6, -24.3, -22.65, .21)
        if i > 0:
            n = pairs[i-1][1]
            wheel(g, n, angles[i-1]+pi+pi/n, 8*(i-1))
        if i < 3:
            wheel(g, pairs[i][0], angles[i], 8*i)
        if i in (1, 2):
            g.sleeve(BLACK, 0, 0, 3, 4.8, 8*(i-1)+2.9, 8*i-2.9, .18)
        if i == 0:
            handwheel(g)
        else:
            g.sleeve(BLACK, 0, 0, 3, 4.8, end-.5, end+.32, .13)
            g.screw(0, 0, end+.32, 3.65, STEEL)
        obj = g.finish()
        animate(obj, [(f, (0, -turns*tau*f/576, 0)) for f in range(0, 577, 4)])
    link_components()
    scene.frame_set(0)
