"""Oldham Misalignment Shaft Coupling. Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import asin, pi, tau, sin, cos, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

STEEL = "machined_steel"
BRASS = "brushed_brass"
BLUE = "anodized_aluminum_cobalt"
BLACK = "oxide_black_steel"
CHROME = "hardened_chrome"
RUBBER = "matte_nitrile_rubber"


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


def coupler_support(name, span, centre_z, journal, offset, mat, colour):
    g = Casting(name)
    width = 128 if span<55 else 140
    g.plate(BLACK,0,0,width-5,62,0,1.88,7,.55)
    g.plate(mat,0,0,width,68,1.88,8.12,8.3,1.11,8)
    g.plate(colour,0,0,width-3,65,8.12,9.15,6.8,.34,8)
    g.plate(mat,0,0,width-6,62,9.15,10,5.3,.22,8)
    for sign in (-1,1):
        x = span*sign
        y = offset*sign
        g.plane()
        for corner in (-26,26):
            g.sleeve(BLACK,x,corner,0,4.18,10,10.82,.21)
            g.screw(x,corner,10.82,3.36,STEEL)
        g.plane("X",(0,y,centre_z))
        arch = [polar(journal+7,pi*i/36) for i in range(37)]
        arch += [(-journal-7,-13),(-20,10-centre_z),(20,10-centre_z),
                 (journal+7,-13)]
        machined(g,mat,arch,[circle(journal+3,48)],x-8,x+8,.81)
        g.turn(BRASS,0,0,[(journal,x-9.5),(journal+5,x-9.5),
               (journal+5.35,x-9.15),(journal+5.35,x-8),(journal+3,x-8),
               (journal+3,x+8),(journal+5.35,x+8),(journal+5.35,x+9.15),
               (journal+5,x+9.5),(journal,x+9.5)],48)
        for v in (-14,14):
            g.screw(v,-19,x+8,2.22,BLACK)
    return g.finish()


def hub(g, side, journal, span, length, xe, radius, mat, colour):
    # Local w points towards the outside end of this coupling.
    axis = "X" if side>0 else "-X"
    g.plane(axis,g.origin)
    g.sleeve(CHROME,0,0,0,journal,xe+1,span+14,.58,48)
    g.turn(mat,0,0,[(journal,xe),(radius-.94,xe),(radius,xe+.94),
           (radius,xe+8),(radius-.92,xe+8.92),(radius-.92,length-1.3),
           (radius-2.22,length),(journal,length)],72)
    g.sleeve(BLACK,0,0,radius-1,radius+.02,length-13.18,length-4.88,.43,60)
    g.sleeve(colour,0,0,radius-.94,radius+.19,length-4.88,length-3.25,.28,60)
    g.sleeve(colour,0,0,journal,journal+6,length,length+1.84,.49,60)
    g.sleeve(BLACK,0,0,journal,journal+4.89,span-11.5,span-9.5,.36,48)
    g.sleeve(BLACK,0,0,journal,journal+4.89,span+9.5,span+11.5,.36,48)
    g.screw(0,0,span+14,journal*.65,STEEL)
    for i in range(6):
        x,y = polar(radius-5.55,i*tau/6)
        g.screw(x,y,length,2.12,STEEL)
    g.plane("Z",g.origin)
    g.screw(side*(length-9),0,radius-.12,2.85,STEEL)
    g.plane("F",g.origin)
    g.screw(side*(length-9),0,radius-.12,2.85,STEEL)
    g.plane(axis,g.origin)

HEIGHT = 40
OFFSET = 2.5
GROOVE = 9.6
R = 27


def slider():
    g = Casting("k012_cross_slider")
    g.plane("X")
    g.sleeve(RUBBER,0,0,0,R,-2,2,.39,72)
    angle = asin(GROOVE/(2*R))
    cheek = [polar(R,angle+(pi-2*angle)*i/34) for i in range(35)]
    for left,right,phase in [(-10.65,-2,0),(2,10.65,pi/2)]:
        for opposite in (0,pi):
            g.stamp(RUBBER,rotate(cheek,phase+opposite),0,0,left,right,.33)
    # A single brass witness on the periphery makes the eccentric orbit legible.
    g.plane()
    g.sleeve(BRASS,0,0,0,1.33,R-.1,R+.31,.08,24)
    return g.finish()


def build_part():
    start_display()
    coupler_support("k012_inspection_saddle",52,HEIGHT,10,OFFSET/2,STEEL,BLUE)
    for side in (-1,1):
        g = Casting("k012_input" if side<0 else "k012_output",(0,side*OFFSET/2,HEIGHT))
        hub(g,side,10,52,36,11,28,BLUE,BRASS)
        # Orthogonal tongues on offset shaft axes slide in opposite faces.
        form = round_rect(48,GROOVE-.08,1.4,8)
        if side>0:
            form = rotate(form,pi/2)
        g.stamp(BLUE,form,0,0,2,11,.39)
        spin(g.finish(),1,0)
    mid = slider()
    spin(mid,1,0)
    # Intersection of the two moving groove centre lines. Twice per revolution
    # the slider describes a circle with radius half the shaft offset.
    frames = []
    for i in range(61):
        t = 2*tau*i/60
        y,z = polar(OFFSET/2,t)
        frames.append((1+i,(0,y*.001,(z+HEIGHT)*.001)))
    animate(mid,frames,"location")
    complete()
