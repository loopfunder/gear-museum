"""Stepped Splined Drive Shaft. Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import acos, atan, pi, tau, sin, cos, tan, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

IRON = "cast_iron_housing"
STEEL = "machined_steel"
BRASS = "brushed_brass"
BLUE = "anodized_aluminum_cobalt"
BLACK = "oxide_black_steel"
CHROME = "hardened_chrome"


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
        elif self.axis == "Y":
            x, y, z = -x, z, y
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
                count = max(1, int(sqrt((x-a)**2+(y-b)**2)/3.5))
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
            e.smooth = e.calc_face_angle() < radians(33)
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


def wheel_profile(teeth, module, helix=0, phase=0, shift=0, pressure=20, samples=5):
    """Sample an involute gear using the normal module and normal pressure angle."""
    b = radians(helix)
    a = radians(pressure)
    at = atan(tan(a)/cos(b))
    rp = teeth*module/(2*cos(b))
    rb = rp*cos(at)
    rf = rp-module*(1.25-shift)
    ra = rp+module*(1+shift)
    pitch = (pi/2+2*shift*tan(a)-.042)/teeth
    def half(r):
        p = acos(min(1, rb/r))
        return pitch+(tan(at)-at)-(tan(p)-p)
    start = max(rb, rf+.19*module)
    fillet = min(.16*module/rp, (pi/teeth-half(start))*.55)
    flank = [(rf, half(start)+fillet)]
    for j in range(samples):
        r = start+(ra-start)*j/(samples-1)
        flank.append((r, half(r)))
    profile = []
    for i in range(teeth):
        t = phase+tau*i/teeth
        profile += [polar(r, t-w) for r,w in flank]
        profile += [polar(r, t+w) for r,w in reversed(flank)]
    return profile, rp


def geared(g, mat, teeth, module, low, high, bore, phase=0, shift=0,
           helix=0, slices=1, samples=5, bevel=.33):
    path, pitch = wheel_profile(teeth, module, helix, phase, shift, samples=samples)
    chamfer = inset(path, bevel)
    def section(outline, z):
        twist = (z-low)*tan(radians(helix))/pitch
        return [g.point(x,y,z) for x,y in rotate(outline, twist)]
    low_edge = section(chamfer, low)
    prev = low_edge
    for i in range(slices+1):
        z = low+bevel+(high-low-2*bevel)*i/slices
        row = section(path, z)
        g.stitch(mat, prev, row)
        prev = row
    high_edge = section(chamfer, high)
    g.stitch(mat, prev, high_edge)
    # The root bore is circular and needs no redundant axial loops.
    step = samples+1
    source = [polar(bore, atan2(y, x)) for x,y in path[::step]]
    a = section(source, low)
    b = section(source, high)
    g.stitch(mat, b, a)
    n = len(path)
    for rim, inside in ((low_edge,a), (high_edge,b)):
        for i in range(0,n,step):
            idx = i//step
            g.face(mat, [rim[(i+j)%n] for j in range(step+1)] +
                   [inside[(idx+1)%len(inside)], inside[idx]])


def start_display(last=61):
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1,last
    scene.render.fps = 24


def spin(obj, turns, axis=2):
    n = bpy.context.scene.frame_end-1
    frames = []
    for i in range(n+1):
        angle = [0.,0.,0.]
        angle[axis] = tau*turns*i/n
        frames.append((i+1, angle))
    animate(obj,frames)


def complete():
    link_components()
    bpy.context.scene.frame_set(1)


def slot(length, width, vertical=False, steps=14):
    h, r = (length-width)/2, width/2
    p = []
    for side in (1,-1):
        for i in range(steps+1):
            t = pi*i/steps-pi/2
            p.append((side*(h+r*cos(t)),side*r*sin(t)))
    return rotate(p,pi/2) if vertical else p

AXIS = (0,0,44)


def bench():
    g = Casting("k010_datum_rail")
    g.plate(BLACK,0,0,194,67,0,1.92,6,.51)
    g.plate(IRON,0,0,200,72,1.92,8.5,8,1.21,9)
    g.plate(STEEL,0,0,196,68,8.5,10,6,.46,8)
    for x in (-90,90):
        for y in (-28,28):
            g.sleeve(BLACK,x,y,0,4.41,10,10.86,.17)
            g.screw(x,y,10.86,3.36,STEEL)
    # A true 90-degree vee, tangent to the 28 mm bearing journals.
    bottom = 44-14*sqrt(2)
    t = 42-bottom
    profile = [(-26,10),(26,10),(26,39),(23,42),(t,42),
               (0,bottom),(-t,42),(-23,42),(-26,39)]
    for x in (-72,72):
        g.plane("X")
        g.stamp(BLUE,profile,0,0,x-11,x+11,.84)
        for y in (-20,20):
            g.screw(y,20,x+11,2.67,STEEL)
        g.plane()
        for y in (-26,26):
            g.plate(BLACK,x,y,14,1.14,12,30,.48,.35)
        g.plane("F")
        for dx in (-5,5):
            g.screw(x+dx,19,26.57,1.89,STEEL)
    g.plane()
    # Division marks on the datum surface are two millimetres apart.
    g.plate(BLACK,0,-28,110,8.8,10,10.72,1.82,.22)
    for j in range(-25,26):
        h = 6.52 if j%5==0 else 3.31
        g.plate(BRASS if j==0 else STEEL,j*2,-24.86-h/2,.46,h,
                10.72,10.94,.16,.07,2)
    return g.finish()


def build_part():
    start_display()
    bench()
    g = Casting("k010_drive_shaft",AXIS).plane("X",AXIS)
    # Journal and relief radii follow the source shaft stations.
    profile = [(0,-119.58),(10,-119.58),(12,-118),(12,-95.6),(13.4,-95.6),
               (14,-95),(14,-91),(13.25,-91),(13.25,-88.7),(14,-88.7),
               (14,-42),(15,-41),(15,-3.4),(18,-3.4),(18,2),
               (18.2,2),(19,2.8),(19,31.2),(18.2,32),(15,32),
               (14,33),(14,88.7),(13.25,88.7),(13.25,91),(14,91),
               (14,92),(13.4,92.6),(11.5,92.6),(11.5,118),(10,119.58),(0,119.58)]
    g.turn(CHROME,0,0,profile,72)
    # A 16-tooth involute spline, 42 mm major diameter.
    geared(g,STEEL,16,7/3,-40,-4,14.90,samples=6,bevel=.29)
    g.sleeve(BLACK,0,0,18,19.5,-2.73,1.16,.36,60)
    g.sleeve(BRASS,0,0,19.45,19.78,-1.6,-.47,.1,60)
    g.stamp(BLACK,circle(17.5,6),0,0,100,111,.71,11.42)
    g.sleeve(BRASS,0,0,11.47,14.19,98.12,100,.34,48)
    g.sleeve(BLACK,0,0,13.18,15.03,-90.63,-89.11,.18,64)
    g.sleeve(BLACK,0,0,13.18,15.03,89.11,90.63,.18,64)
    for face in ("X","-X"):
        g.plane(face,AXIS)
        g.sleeve(BLACK,0,0,0,5.1,119.58,119.82,.1,40)
        g.sleeve(STEEL,0,0,0,2.8,119.82,120,.06,36)
    g.plane("Z",AXIS)
    g.stamp(BLACK,slot(22,5.5),17,0,18.61,20.72,.27)
    spin(g.finish(),1,0)
    complete()
