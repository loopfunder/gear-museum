"""Deep-Groove Ball Bearing 6208 Assembly. Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import acos, pi, tau, sin, cos, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

STEEL = "machined_steel"
BRASS = "brushed_brass"
BLUE = "anodized_aluminum_cobalt"
BLACK = "oxide_black_steel"
CHROME = "hardened_chrome"
IVORY = "ceramic_bearing_white"
DARK = "anodized_aluminum_dark"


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


def window_web(g, mat, r0, r1, low, high, count, hole, angle=0):
    """A single closed annular web with radiused circular inspection holes."""
    step = 12
    n = count*step
    mid = (r0+r1)/2
    start = angle-pi/count
    outer = [[g.point(x, y, z) for x,y in circle(r1, n, start)] for z in (low, high)]
    inner = [[g.point(x, y, z) for x,y in circle(r0, n, start)] for z in (low, high)]
    seam = [[g.point(x, y, z) for x,y in circle(mid, count, start)] for z in (low, high)]
    g.stitch(mat, *outer)
    g.stitch(mat, *inner)
    for i in range(count):
        centre = polar(mid, angle+tau*i/count)
        circ = []
        for off in range(step+1):
            circ.append(polar(r1, start+tau*(i*step+off)/n))
        circ.append(polar(mid, start+tau*(i+1)/count))
        for off in range(step,-1,-1):
            circ.append(polar(r0, start+tau*(i*step+off)/n))
        circ.append(polar(mid, start+tau*i/count))
        # Distribute samples by polar angle about this individual hole.
        angles = [atan2(y-centre[1], x-centre[0]) for x,y in circ]
        rims = []
        for radius, z in ((hole+.4,low),(hole,low+.4),(hole,high-.4),(hole+.4,high)):
            rims.append([g.point(centre[0]+radius*cos(a), centre[1]+radius*sin(a), z)
                         for a in angles])
        for a,b in zip(rims, rims[1:]):
            g.stitch(mat,a,b)
        for j in (0,1):
            ids = [(i*step+k)%n for k in range(step+1)]
            boundary = [outer[j][k] for k in ids]+[seam[j][(i+1)%count]]
            boundary += [inner[j][k] for k in reversed(ids)]+[seam[j][i]]
            g.stitch(mat, boundary, rims[3*j])


def markers(g, mat, count, radius, z, size, offset=0):
    """Index one station in contrasting metal, for motion legibility."""
    for i in range(count):
        a = offset+i*tau/count
        x,y = polar(radius, a)
        g.sleeve(BLUE if i==0 else mat, x,y,0,size,z,z+.42,.12,20)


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

RADIUS = 6
PITCH = 30
COUNT = 9
MID = 11


def bearing_rings():
    g = Casting("k008_mounting_seat")
    g.turn(DARK,0,0,[(0,0),(46.9,0),(48,1.1),(48,4.3),(47.3,5),
           (44.6,5),(44.6,17.46),(44.06,18),(40,18),(40,2),(0,2)],108)
    g.sleeve(BLACK,0,0,44.49,45.36,8,9.94,.28,108)
    g.sleeve(BRASS,0,0,44.49,45.05,14.4,15.2,.21,108)
    for i in range(6):
        x,y=polar(42.17,tau*i/6)
        g.screw(x,y,18,1.39,BRASS)
    # The two concave raceways have a slightly larger osculating radius
    # than the balls. Only the centre line has full radial contact.
    groove = []
    for i in range(-6,7):
        h = i*.615
        groove.append((sqrt(6.35**2-h*h)-.35, MID+h))
    outer = [(PITCH+r,z) for r,z in reversed(groove)]
    inner = [(PITCH-r,z) for r,z in groove]
    g.turn(CHROME,0,0,[(35.44,2),(39.34,2),(40,2.66),(40,19.33),
             (39.33,20),(35.4,20),(34.83,19.43),(34.83,15.12)]+outer+
             [(34.83,6.88),(34.83,2.61)],108)
    g.sleeve(BLACK,0,0,37.8,38.3,20,20.17,.048,108)
    g.finish()
    a = Casting("k008_inner_race")
    a.turn(CHROME,0,0,[(20,2.55),(20.55,2),(25.6,2),(26.19,2.59),
             (26.19,4.18),(25.15,4.18),(25.15,6.88)]+inner+
             [(25.15,15.12),(25.15,19.36),(24.51,20),(20.64,20),(20,19.36)],108)
    # Recess the shaft end to expose the bearing's 40 mm opening.
    a.turn(DARK,0,0,[(0,2),(19.94,2),(19.94,10.3),(19.24,11),(0,11)],72)
    a.sleeve(BRASS,0,0,0,12,11,12.1,.28,48)
    a.screw(0,0,12.1,7.7,BLACK)
    markers(a,DARK,9,22.51,20,1.01)
    return a.finish()


def retainer():
    g = Casting("k008_retainer_cage")
    # Lower strip and formed shoulders, open above for inspection.
    g.sleeve(BRASS,0,0,25.54,26.95,4.18,4.68,.08,108)
    window_web(g, BRASS,25.95,34.05,4.68,5.62,COUNT,3.17)
    for i in range(COUNT):
        t = tau*(i+.5)/COUNT
        x,y = polar(PITCH,t)
        g.sleeve(BRASS,x,y,0,2.27,5.62,14.96,.26,24)
        # Two scalloped sides follow the adjacent balls, at running clearance.
        outline = []
        for j in range(13):
            r = 26.33+7.34*j/12
            a = acos((r*r+PITCH**2-5.43**2)/(2*r*PITCH))
            outline.append(polar(r,t-pi/COUNT+a))
        for j in range(12,-1,-1):
            r = 26.33+7.34*j/12
            a = acos((r*r+PITCH**2-5.43**2)/(2*r*PITCH))
            outline.append(polar(r,t+pi/COUNT-a))
        g.stamp(BRASS,outline,0,0,14.96,16.21,.18)
        g.sleeve(BLACK,x,y,0,1.72,16.21,16.55,.08,20)
        g.sleeve(BRASS,x,y,0,1.26,16.55,17.18,.19,20)
    return g.finish()


def build_part():
    # Inner race retains two turns per 60 frames. A 150-frame period
    # also closes the retainer and all the rolling elements exactly.
    start_display(151)
    race = bearing_rings()
    cage = retainer()
    spin(race,5)
    # Rolling without slip on the fixed outer race gives a 2/5 cage speed.
    spin(cage,2)
    for i in range(COUNT):
        centre = (*polar(PITCH,tau*i/COUNT),MID)
        ball = Casting("k008_ball_"+str(i+1),centre).plane("Z",centre)
        profile = [(0,-RADIUS)]+[polar(RADIUS,pi*(j/20-.5)) for j in range(1,20)]
        ball.turn(IVORY,0,0,profile+[(0,RADIUS)],36)
        obj = ball.finish()
        obj.parent = cage
        # The ball turns ten times in world space, opposite the orbit.
        spin(obj,-12)
    complete()
