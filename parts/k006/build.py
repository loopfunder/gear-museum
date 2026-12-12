"""Straight Bevel Gear Pair (16T : 24T, 90 deg). Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import acos, pi, tau, sin, cos, tan, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

IRON = "cast_iron_housing"
STEEL = "machined_steel"
BRASS = "brushed_brass"
BRONZE = "phosphor_bronze"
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

APEX = (0, 0, 68)


def bevel_teeth(g, mat, count, mate, width, bore, phase=0):
    """Straight teeth projected off the involute of the virtual back cone."""
    m = 3.5
    d = atan2(count,mate)
    c,s = cos(d),sin(d)
    pitch = count*m/2
    cone = pitch/s
    virtual = pitch/c
    rb = virtual*cos(radians(20))
    a = radians(20)
    def flank(t):
        p = acos(min(1, rb/(virtual+t)))
        return (pi/2-.105)/count+(tan(a)-a-tan(p)+p)/c
    t0 = max(-1.04*m,rb-virtual)
    sample = [(-1.25*m,flank(t0)+.012)]
    sample += [(v,flank(v)) for i in range(6) for v in [t0+(m-t0)*i/5]]
    def ring(k,edge):
        outer,inner,heel = [],[],[]
        for i in range(count):
            centre = phase+tau*i/count
            for side,points in ((-1,sample),(1,reversed(sample))):
                for depth,angle in points:
                    u = centre+side*(angle-edge*.003*max(depth,0)/m)
                    t = depth-.08*edge*max(depth,0)
                    p = (pitch+t*c)*k
                    z = (-cone*c+t*s)*k
                    outer.append(g.point(*polar(p,u),z))
                    if edge:
                        z0 = (-cone*c-1.42*m*s)*k
                        heel.append(g.point(*polar((pitch-1.42*m*c)*k,u),z0))
                        inner.append(g.point(*polar(bore,u),z0))
        return outer,inner,heel
    rows = [ring(1,1),ring(1-.44/cone,0),
            ring(1-(width-.44)/cone,0),ring(1-width/cone,1)]
    for i in range(3):
        g.stitch(mat,rows[i][0],rows[i+1][0])
    for i in (0,3):
        outer,inner,heel = rows[i]
        g.stitch(mat,outer,heel)
        g.stitch(mat,heel,inner)
    g.stitch(mat,rows[0][1],rows[3][1])


def bracket():
    a = Casting("k006_gearbox_frame")
    a.plate(BLACK,-14,0,142,104,0,2.6,9,.71)
    a.plate(IRON,-14,0,148,110,2.6,12,11,1.47,8)
    a.plate(BRASS,-14,0,145,107,12,12.9,9.5,.31,8)
    a.plate(IRON,-14,0,143,105,12.9,14,8.5,.31,8)
    a.sleeve(IRON, 0,0,0,25,14,23.4,1.2,60)
    a.sleeve(BLACK,0,0,0,22.35,23.4,25.7,.58,60)
    a.sleeve(BRASS,0,0,0,18.2,25.7,30,.48,60)
    a.sleeve(CHROME,0,0,0,8.5,30,59,.36,48)
    a.sleeve(BLACK,0,0,8.5,12.4,52.5,55,.46,48)
    a.screw(0,0,59,5.8,CHROME)
    for x in (-76,46):
        for y in (-42,42):
            a.sleeve(BRASS,x,y,0,6.8,14,15.04,.23)
            a.screw(x,y,15.04,4.98,BLACK)
    # A radiused shoulder and paired webs brace the horizontal shaft.
    a.plane("X", APEX)
    arch = [polar(24,tau*j/64) for j in range(33)]
    arch += [(-24,-26),(-30,-49),(-30,-54),(30,-54),(30,-49),(24,-26)]
    a.stamp(IRON,arch,0,0,-76,-54,.87,15.02)
    a.turn(BRASS,0,0,[(8.5,-79),(18,-79),(18.7,-78.3),(18.7,-76),
          (15.02,-76),(15.02,-54),(18.7,-54),(18.7,-51),(17.7,-50),(8.5,-50)],48)
    a.sleeve(CHROME,0,0,0,8.5,-82,-16,.5,48)
    a.sleeve(BLACK,0,0,8.5,12,-24,-21,.41,48)
    for x in (-19.3,19.3):
        a.screw(x,-21,-54,3.08,CHROME)
    a.plane("-X", APEX)
    a.screw(0,0,82,6.55,BLACK)
    a.plane("F")
    for y in (-22,22):
        a.stamp(IRON,[(-55,14),(-24,14),(-24,17),(-49,45),(-55,45)],
                0,0,y-3.8,y+3.8,.97)
    a.plane()
    a.sleeve(BLACK,-65,0,0,4,91.65,94,.32,32)
    a.sleeve(BRASS,-65,0,0,2.6,94,96.4,.37,32)
    return a.finish()


def build_part():
    start_display()
    bracket()
    pinion = Casting("k006_bevel_pinion_16t", APEX).plane("X", APEX)
    bevel_teeth(pinion, CHROME,16,24,16,13.4)
    pinion.sleeve(CHROME,0,0,8.64,13.64,-50,-24,.52,56)
    pinion.sleeve(BLACK,0,0,13.55,15.85,-48,-45.2,.39,48)
    pinion.sleeve(BRASS,0,0,13.55,14.96,-28.2,-26.8,.26,48)
    spin(pinion.finish(),3,0)
    wheel = Casting("k006_bevel_gear_24t", APEX).plane("Z", APEX)
    bevel_teeth(wheel,BRONZE,24,16,16,21.5,pi/24)
    wheel.sleeve(BRONZE,0,0,8.64,16,-38,-15.5,.78,64)
    wheel.sleeve(BRONZE,0,0,15.8,21.84,-30.1,-19.4,.59,64)
    wheel.sleeve(BRASS,0,0,16,21.15,-19.4,-18,.32,64)
    for i in range(6):
        x,y=polar(18.55,i*tau/6)
        wheel.screw(x,y,-18,1.88,BLACK)
    spin(wheel.finish(),-2)
    complete()
