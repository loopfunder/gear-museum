"""Worm & Worm Wheel Reduction Stage (2-Start : 24T). Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, tan, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

IRON = "cast_iron_housing"
STEEL = "machined_steel"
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

WHEEL_R = 40
WORM_R = 12
TEETH = 24
STARTS = 2
CENTRES = WHEEL_R+WORM_R
ANGLE = radians(20)
PITCH = tau*WHEEL_R/TEETH
ADVANCE = PITCH*STARTS/tau
RATIO = TEETH/STARTS
AXIS = (0,-CENTRES,36)


def thread_radius(q, relief=0):
    """Trapezoidal axial profile, periodically wrapped to the two starts."""
    q = abs((q+PITCH/2)%PITCH-PITCH/2)
    flank = WORM_R+(PITCH/4-.12+relief-q)/tan(ANGLE)
    return min(15.14+relief,max(8.5+relief,flank))


def worm():
    g = Casting("k014_two_start_worm",AXIS).plane("X",AXIS)
    # The cross section advances one tooth pitch in half a rotation.
    a = (PITCH/4-.12-(15.14-WORM_R)*tan(ANGLE))/ADVANCE
    b = (PITCH/4-.12+(WORM_R-8.5)*tan(ANGLE))/ADVANCE
    flank = [0,a/3,2*a/3,a,(3*a+b)/4,(a+b)/2,(a+3*b)/4,b,b+.124,b+.258]
    angles = [j*pi+t for j in (0,1) for t in [-v for v in reversed(flank[1:])]+flank]
    cross = [(t,thread_radius(ADVANCE*t)) for t in angles]
    prev = None
    for i in range(115):
        x = -31+62*i/114
        f = min(1,(31-abs(x))/2.2)
        ring = [g.point(*polar(8.5+(r-8.5)*f, t+x/ADVANCE),x) for t,r in cross]
        if prev:
            g.stitch(CHROME,prev,ring)
        else:
            g.face(CHROME,ring[::-1])
        prev = ring
    g.face(CHROME,prev)
    for side in (-1,1):
        g.plane("X" if side>0 else "-X",AXIS)
        g.sleeve(CHROME,0,0,0,8.5,31,72,.45,48)
        g.sleeve(BLACK,0,0,8.5,11.25,39.5,43.5,.42,36)
        g.sleeve(BLACK,0,0,8.5,11.25,64.5,68.5,.42,36)
        g.screw(0,0,72,5.86,CHROME)
    return g.finish()


def hob_radius(phase, h, sweep):
    """Envelope of a rotating hob, sampled in the wheel's frame.

    At contact angle u from the wheel's front, the worm advances by
    (phase-u) times its transmission ratio. Keep the closest cutting pass.
    """
    lo,hi = 32,43.1+.015*h*h
    for i in range(16):
        mid = (lo+hi)/2
        outside = True
        for u,c,s in sweep:
            y = CENTRES-mid*c
            q = mid*s-ADVANCE*atan2(h,y)+WHEEL_R*(phase-u)
            cutter = thread_radius(q,.28)
            if y*y+h*h < cutter*cutter:
                outside = False
                break
        if outside:
            lo = mid
        else:
            hi = mid
    return lo


def throated_wheel():
    g = Casting("k014_worm_wheel")
    # Evaluate one pitch at each height, then repeat the actual envelope.
    sweep = [(u,cos(u),sin(u)) for i in range(-34,35) for u in [.018*i]]
    layers = [-10,-9.52]+[j*1.6 for j in range(-5,6)]+[9.52,10]
    rows = []
    count = 18
    for h in layers:
        lead = atan2(h,WORM_R)/RATIO
        path = []
        for j in range(count):
            phase = lead+tau*(j/count-.5)/TEETH
            r = hob_radius(phase,h,sweep)
            path.append((phase,r-(.46 if abs(h)==10 else 0)))
        outer = [g.point(*polar(r,phase+tau*i/TEETH-pi/2),36+h)
                 for i in range(TEETH) for phase,r in path]
        rows.append(outer)
    for a,b in zip(rows,rows[1:]):
        g.stitch(BRONZE,a,b)
    bore = []
    for h,edge in ((-10,rows[0]),(10,rows[-1])):
        lead = atan2(h,WORM_R)/RATIO
        loop = [g.point(x,y,36+h) for x,y in
                circle(28,TEETH*3,lead-pi/TEETH-pi/2)]
        for j in range(TEETH*3):
            face = [edge[(j*6+k)%len(edge)] for k in range(7)]
            g.face(BRONZE,face+[loop[(j+1)%len(loop)],loop[j]])
        bore.append(loop)
    g.stitch(BRONZE,*bore)
    window_web(g,BRONZE,16.76,28.38,30,42,8,3.53)
    g.sleeve(BRONZE,0,0,10.11,17,24,49,.84,56)
    g.sleeve(BLACK,0,0,28.85,29.92,46,46.36,.11,72)
    # One dot per input turn. A paired black index marks the output datum.
    for i in range(12):
        x,y = polar(32.82,i*tau/12)
        g.sleeve(BLACK if i==0 else CHROME,x,y,0,1.28,46,46.45,.12,20)
    g.sleeve(BLACK,36.33,0,0,1.28,46,46.45,.12,20)
    return g.finish()


def saddle():
    a = Casting("k014_saddle")
    a.plate(BLACK,0,-15,135,125,0,2,8,.45)
    a.plate(IRON,0,-15,140,130,2,10,11,1.1)
    a.plate(CHROME,0,-15,137,127,10,10.95,9.5,.28)
    a.plate(IRON,0,-15,135,125,10.95,12,8.5,.32)
    a.sleeve(BLACK,0,0,0,23,12,21,.83,48)
    a.sleeve(CHROME,0,0,0,20,21,24,.56,48)
    a.sleeve(CHROME,0,0,0,10,24,56,.53,48)
    a.sleeve(BLACK,0,0,10,14.25,49,52,.41,48)
    a.screw(0,0,56,6.8,CHROME)
    for x in (-55,55):
        for y in (-72,39):
            a.sleeve(BRONZE,x,y,0,5,12,13.05,.21,28)
            a.screw(x,y,13.05,3.92,CHROME)
    a.plane("X",AXIS)
    for x in (-54,54):
        outline = [polar(16,pi*i/30) for i in range(31)]
        outline.extend([(-16,-9),(-17,-24),(17,-24),(16,-9)])
        machined(a,IRON,outline,[circle(11.32,48)],x-8,x+8,.64)
        a.turn(BRONZE,0,0,[(8.5,x-10.5),(13.25,x-10.5),(13.83,x-9.92),
               (13.83,x-8),(11.32,x-8),(11.32,x+8),(13.83,x+8),
               (13.83,x+9.92),(13.25,x+10.5),(8.5,x+10.5)],48)
    return a.finish()


def build_part():
    start_display(145)
    saddle()
    spin(worm(),12,0)
    spin(throated_wheel(),-1)
    complete()
