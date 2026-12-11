"""A hand-driven precision rack stage. Geometry is dimensioned in mm.

Both profiles have a 22.5-degree pressure angle. The pinion tooth at
six o'clock starts in the central rack space. For each angular sample,
the rack position and the index come from the pitch radius, not from
a separate approximation of the motion.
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
            e.smooth = e.calc_face_angle() < radians(32)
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


MODULE = 3.5
TEETH = 16
PRESSURE = 22.5
RP = MODULE * TEETH / 2
PITCH = pi*MODULE
PITCH_Y = -5.0
AXIS = (0, PITCH_Y + RP, 0)
RAILS = (-28, -46)


def readout(a):
    a.plane()
    for x in (-37, 37):
        a.plate(IRON, x, -60, 15, 9.4, 9, 11.5, 2.5, .53)
        a.plate(IRON, x, -60, 11, 8.2, 11.5, 26.8, 2.5, .52)
        a.plane("F")
        a.plate(BLUE, x, 19, 5.8, 11.6, 64.1, 64.9, 1.7, .27)
        a.screw(x, 19, 64.9, 1.92)
        a.plane()
    a.plate(IRON, 0, -60, 88, 8.6, 26.8, 30.3, 2.25, .55)
    a.plate(BRASS, 0, -60, 85, 7.8, 30.3, 31, 2.3, .22)
    a.plate(BLACK, 0, -60, 83.8, 6.6, 31, 31.3, 1.8, .08)
    for i in range(-20, 21):
        h = 5.4 if i % 10 == 0 else (4.2 if i % 5 == 0 else 2.50)
        w = .35 if i % 5 == 0 else .22
        mark = BRASS if i % 5 == 0 else STEEL
        a.plate(mark, i, -57.3-h/2, w, h, 31.3, 31.44, .075, 0, 2)
    for sign in (-1, 1):
        a.screw(sign*37.5, -60, 31.3, 1.55)
        tip = [(32, -60), (28, -62.2), (28, -60.48), (24, -60.48),
               (24, -59.52), (28, -59.52), (28, -57.8)]
        a.stamp(BRASS, [(sign*x, y) for x,y in tip], 0, 0, 31.30, 31.45)


def fixed_frame():
    a = Casting("k021_guide_frame")
    a.plate(BLACK, 0, 0, 143, 130, 0, 2, 8, .45, 9)
    a.plate(IRON, 0, 0, 148, 134, 2, 8.2, 9, 1.2, 10)
    a.plate(STEEL, 0, 0, 145.5, 131.5, 8.2, 9, 8.2, .21, 9)
    for sx in (-65, 65):
        for sy in (-59, 59):
            a.sleeve(BLACK, sx, sy, 0, 4.25, 9, 9.8, .18)
            a.screw(sx, sy, 9.8, 3.35)
    # Chamfered pedestal and counterbored bronze bush under the pinion.
    a.plane("Z", AXIS)
    a.sleeve(IRON, 0, 0, 0, 35, 9, 13, .89, 56)
    a.sleeve(BLACK, 0, 0, 0, 32, 13, 14, .29, 56)
    a.sleeve(BRASS, 0, 0, 27.5, 28.1, 14, 14.25, .06, 56)
    a.turn(IRON, 0, 0, [(5.08, 14), (16.65, 14), (17.15, 14.6),
                (17.15, 16.6), (15.8, 17.95), (15.8, 24.85), (17.15, 26.2),
                (17.15, 28.1), (16.45, 28.8), (5.08, 28.8)], 48)
    for z in (19.1, 22.8):
        a.sleeve(BRONZE, 0, 0, 15.8, 16.2, z, z+.93, .12, 48)
    a.sleeve(BRONZE, 0, 0, 5.08, 13.5, 28.8, 30.8, .47, 48)
    a.sleeve(STEEL, 0, 0, 5.08, 9.1, 30.8, 32, .23, 36)
    for j in range(6):
        x, y = polar(21, j*tau/6)
        a.screw(x, y, 14, 2.95)
    # Four bed feet rise into bored rail bosses. Rails run uninterrupted.
    for y in RAILS:
        a.plane("X", (0, y, 21))
        a.sleeve(STEEL, 0, 0, 0, 4, -71, 71, .3, 24)
        for x in (-66, 66):
            a.stamp(IRON, round_rect(15, 15, 3.5), 0, 0, x-5, x+5, .55, 4)
            a.sleeve(BRASS, 0, 0, 4, 6.05, x-5.7, x-5, .16)
            a.sleeve(BRASS, 0, 0, 4, 6.05, x+5, x+5.7, .16)
    a.plane()
    for sx in (-66, 66):
        a.plate(IRON, sx, -37, 11, 35.8, 9, 13.5, 2, .58)
        for y in RAILS:
            a.screw(sx, y, 28.5, 2.35)
        # Raised ventilated shoulders visually separate the crank and guides.
        x = sx*.77
        a.plate(BLACK, x, 27, 24, 50, 9, 10.4, 5, .53)
        a.plate(IRON, x, 27, 22, 48, 10.4, 17.5, 4.3, .75)
        for i in range(9):
            y = 12.6+i*3.6
            a.plate(BLACK, x, y, 15, 2.0, 17.5, 17.82, .89, .1, 3)
            a.plate(STEEL, x, y+.36, 13.5, .82, 17.82, 18.22, .33, .13, 3)
        for sy in (7.2, 46.8):
            a.screw(x, sy, 17.5, 1.55)
    readout(a)
    return a.finish()


def pinion():
    g = Casting("k021_crank_and_pinion", AXIS)
    g.plane("Z", AXIS)
    _rim(g, BRASS, TEETH, MODULE, -pi/2, 32, 40, 18.7, PRESSURE)
    g.sleeve(BRONZE, 0, 0, 19.6, 20.7, 40, 40.24, .08, 56)
    g.sleeve(STEEL, 0, 0, 0, 5, 14, 43.2, .33, 36)
    g.sleeve(BRASS, 0, 0, 5, 9.5, 32, 41.5, .38, 48)
    g.sleeve(BLACK, 0, 0, 5, 8.5, 41.5, 43.2, .24, 48)
    g.screw(0, 0, 43.2, 5.9)
    spider(g, BRASS, 9.5, 18.7, 36, 6, 4.4, -.34)
    for j in range(6):
        x, y = polar(22.0, tau*j/6)
        g.sleeve(BLUE if j == 3 else BRONZE, x, y, 0, .86, 40, 40.25, .07, 16)
    # A radial crank hinged to the full-thickness rim, outside the rack plane.
    g.sleeve(STEEL, 0, 22, 0, 3.1, 40, 43.3, .42)
    g.sleeve(BLACK, 0, 22, 0, 4.4, 43.3, 46.1, .45)
    flutes = [polar(r, tau*(i+dt)/32) for i in range(32)
              for r, dt in [(5.4, -.50), (6.1, -.19), (6.1, .19)]]
    g.stamp(BLUE, flutes, 0, 22, 46.1, 58.8, .26)
    g.sleeve(BRASS, 0, 22, 0, 5.0, 58.8, 59.7, .30, 32)
    g.screw(0, 22, 59.7, 3.2, BLACK)
    return g.finish()


def carriage():
    g = Casting("k021_rack_and_slide")
    for sy in RAILS:
        for sx in (-21, 21):
            g.plane("X", (0, sy, 21))
            g.stamp(BLUE, round_rect(14.7, 16, 3.0), 0, 0, sx-8.5, sx+8.5, .34, 5.25)
            g.sleeve(BRONZE, 0, 0, 4, 5.25, sx-9.25, sx+9.25, .24)
    g.plane()
    g.plate(BLUE, 0, -33, 65, 42, 29, 31.8, 3.1, .56)
    g.plate(BLACK, 0, -35.5, 61, 33, 31.8, 33.25, 2.5, .31)
    g.plate(BLUE, 0, -35.5, 58, 30, 33.25, 37.6, 2.8, .60)
    for x in (-21, 21):
        for y in RAILS:
            g.sleeve(BLACK, x, y, 0, 3.65, 37.6, 38.15, .16)
            g.screw(x, y, 38.15, 2.58)
    # Recessed-look shoulder strips leave the two mounting lands visible.
    for y in (-28, -36, -44):
        g.plate(BLACK, 0, y, 28, 3.8, 37.6, 38.3, 1.8, .27)
        g.plate(STEEL, 0, y, 23, 1, 38.3, 38.58, .45, .09)
    tip = [(-3.4, -49), (-3.4, -53), (0, -57), (3.4, -53), (3.4, -49)]
    g.stamp(BRASS, tip, 0, 0, 37.6, 38.66, .17)
    g.screw(0, -51.5, 38.66, 1.55)
    # Rack strip. At the pitch line the nominal tooth is half a pitch wide.
    root = PITCH_Y - 1.25*MODULE
    top = PITCH_Y + MODULE
    half = PITCH*.25-.028*MODULE
    a = half - MODULE*tan(radians(PRESSURE))
    b = half + 1.25*MODULE*tan(radians(PRESSURE))
    path = [(-5*PITCH, -17), (5*PITCH, -17), (5*PITCH, root)]
    for j in range(10):
        x = (4.5-j)*PITCH
        path += [(x+b, root), (x+a, top), (x-a, top), (x-b, root)]
    path += [(-5*PITCH, root)]
    g.stamp(STEEL, path, 0, 0, 31.8, 40, .24)
    for x in (-24, 0, 24):
        g.screw(x, -13, 40, 2.17, BLACK)
    return g.finish()


def build_part():
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 0, 144
    scene.render.fps = 24
    fixed_frame()
    wheel, slide = pinion(), carriage()
    samples = [(f, 18*sin(tau*f/144)) for f in range(145)]
    animate(wheel, [(f, (0, 0, x/RP)) for f,x in samples])
    animate(slide, [(f, (x*.001, 0, 0)) for f,x in samples], "location")
    link_components()
    scene.frame_set(0)
