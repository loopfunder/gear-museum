"""Pillow-Block Flanged Bearing Housing (UCP205). Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

IRON = "cast_iron_housing"
STEEL = "machined_steel"
BRASS = "brushed_brass"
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


def shifted(path, u, v):
    return [(x+u,y+v) for x,y in path]


def slot(length, width, vertical=False, steps=14):
    h, r = (length-width)/2, width/2
    p = []
    for side in (1,-1):
        for i in range(steps+1):
            t = pi*i/steps-pi/2
            p.append((side*(h+r*cos(t)),side*r*sin(t)))
    return rotate(p,pi/2) if vertical else p


def machined(g, mat, outline, voids, low, high, fillet):
    """Through-cut stock with continuous bevels on the plate and every hole."""
    from mathutils import Vector, geometry
    profiles = [outline]+[hole[::-1] for hole in voids]
    caps,lo,hi = [], [], []
    for path in profiles:
        small = inset(path,fillet)
        caps.append([Vector((x,y,0)) for x,y in small])
        cuts = [(small,low),(path,low+fillet),(path,high-fillet),(small,high)]
        rows = [[g.point(x,y,w) for x,y in ring] for ring,w in cuts]
        for i in range(3):
            g.stitch(mat,rows[i],rows[i+1])
        lo.extend(rows[0])
        hi.extend(rows[-1])
    for tri in geometry.tessellate_polygon(caps):
        g.face(mat, [lo[i] for i in tri])
        g.face(mat, [hi[i] for i in reversed(tri)])

AXIS = (0, 0, 44)


def pillow():
    g = Casting("k009_housing")
    slots = [shifted(slot(21,12.8),x,0) for x in (-56,56)]
    machined(g,IRON,round_rect(142,40,7.8,10),slots,0,15,.94)
    # Real slotted feet and shouldered fasteners on the original centres.
    for x in (-56,56):
        g.sleeve(STEEL,x,0,5.9,10.28,15,16.8,.29,52)
        g.sleeve(BLACK,x,0,0,5.86,.56,16.8,.36,32)
        g.stamp(BLACK,circle(7.25,6),x,0,16.8,22.95,.62)
        g.sleeve(STEEL,x,0,0,4.62,22.95,23.25,.09,32)
    g.plane("F",AXIS)
    arch = [polar(38,pi*i/56) for i in range(57)]
    arch += [(-38,-10),(-42,-22),(-42,-29),(42,-29),(42,-22),(38,-10)]
    machined(g,IRON,arch,[circle(25,80)],-18,18,1.16)
    # Paired tapered ribs widen into the foot.
    for sign in (-1,1):
        outline = [(sign*x,y) for x,y in
                   [(31,-29),(45.5,-29),(45.5,-23),(39,2),(35,7),(31,7)]]
        if sign<0:
            outline.reverse()
        g.stamp(IRON,outline,0,0,-9,9,1.19)
    g.sleeve(STEEL,0,0,18.35,25,-17.74,17.74,.43,80)
    for sign in (-1,1):
        g.plane("F" if sign==1 else "Y",AXIS)
        g.sleeve(IRON,0,0,25,32.83,17.57,19.53,.57,80)
        g.sleeve(BLACK,0,0,17.64,24.14,17.74,19.32,.29,80)
        g.sleeve(BRASS,0,0,22.76,23.27,19.32,19.6,.09,80)
        g.sleeve(STEEL,0,0,18.46,21.55,19.32,19.93,.18,80)
        for k in range(4):
            x,y=polar(29,tau*k/4+pi/4)
            g.screw(x,y,19.53,2.33,BLACK)
    # Turned lubrication fitting on its own machined pad.
    g.plane()
    g.sleeve(IRON,0,0,0,9.04,80.5,85,.76,48)
    g.sleeve(BLACK,0,0,0,5.22,85,85.9,.22,32)
    g.stamp(BRASS,circle(4.75,6),0,0,85.9,89,.35)
    g.turn(BRASS,0,0,[(0,89),(3.37,89),(2.33,90.37),(2.33,91.15),
           (3.14,92.07),(3.14,93.35),(2.52,94.35),(1.76,94.83),(0,94.83)],32)
    g.sleeve(STEEL,0,0,0,1.14,94.83,95.31,.2)
    return g.finish()


def build_part():
    start_display()
    pillow()
    g = Casting("k009_shaft_stub",AXIS).plane("F",AXIS)
    g.turn(CHROME,0,0,[(0,-48),(11.58,-48),(12.5,-47.08),
           (12.5,47.08),(11.58,48),(0,48)],72)
    g.sleeve(STEEL,0,0,12.5,17.64,-22,22,.56,80)
    for sign in (-1,1):
        g.plane("F" if sign==1 else "Y",AXIS)
        g.turn(BLACK,0,0,[(12.5,22),(16.95,22),(17.51,22.56),(17.51,29.86),
               (16.87,30.5),(12.5,30.5)],64)
        g.sleeve(BRASS,0,0,17.5,17.82,24,25.1,.13,64)
        g.sleeve(BLACK,0,0,0,6.9,48,48.35,.1,40)
        g.screw(0,0,48.35,4.86,STEEL,.77)
        g.plane("X",AXIS)
        g.screw(sign*26.91,0,17.33,2.18,STEEL)
    spin(g.finish(),1,1)
    complete()
