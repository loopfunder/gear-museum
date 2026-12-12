"""Herringbone Double-Helical Gear 24T. Original exhibit by ~gear-kit-smith.

CC0. Maintainer revision for the Gear Museum. Dimensions in mm.
One Blender unit equals one metre. The source rebuilds every finish and motion.
"""
import bpy
import bmesh
from math import acos, asin, atan, pi, tau, sin, cos, tan, sqrt, atan2, radians
from kit.lib.materials import load_material, apply_box_uv

STEEL = "machined_steel"
BRONZE = "phosphor_bronze"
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


def shaft_seat(g, mat, shaft, r, z0, z1, key, depth):
    """Ring whose bore has a straight-sided key seat and a flat bottom."""
    a = asin(key/(2*shaft))
    start = pi/2+a
    path = [polar(shaft, start+(tau-2*a)*j/56) for j in range(57)]
    path += [(key/2, shaft+depth), (-key/2, shaft+depth)]
    rows = [[g.point(x,y,z) for x,y in path] for z in (z0,z1)]
    angles = [atan2(y,x) for x,y in path]
    for radius, z in ((r-.64,z1),(r,z1-.64),(r,z0+.64),(r-.64,z0)):
        rows.append([g.point(*polar(radius,t),z) for t in angles])
    for a,b in zip(rows, rows[1:]+rows[:1]):
        g.stitch(mat, a, b)


def keyed(g, mat, shaft, radius, top, end):
    # The captive key and the shaft travel with the hub.
    key = 6 if shaft >= 11 else 5
    depth = 2.85 if shaft >= 11 else 2.35
    shaft_seat(g, mat, shaft, radius, 5, top, key, depth)
    g.turn(CHROME, 0,0, [(0,5), (shaft-.28,5), (shaft-.04,5.24),
           (shaft-.04,end-1.03), (shaft-.42,end-.58), (shaft-1,end), (0,end)], 64)
    g.plate(STEEL, 0, shaft+depth/2-.15, key-.08, depth+.22, 7, top-.12, .46, .16)
    g.sleeve(BLACK, 0,0, 0, shaft*.78, end, end+.9, .15, 40)
    g.screw(0,0,end+.9, shaft*.56, mat, .74)


def stand(name, mat, r):
    g = Casting(name)
    g.turn(BLACK, 0,0, [(0,0),(r-1.1,0),(r-.35,.75),(r-.35,1.4),
                   (r-1.1,2.15),(0,2.15)], 72)
    g.turn(mat, 0,0, [(0,2.15),(r-.4,2.15),(r,2.55),(r,3.55),
                   (r-.45,4),(r-1.65,4),(r-1.65,4.65),(r-2,5),(0,5)], 72)
    return g.finish()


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


def build_part():
    start_display()
    stand("k005_thrust_collar",BRONZE,28)
    g = Casting("k005_herringbone_gear")
    b = radians(20)
    angle = 16*tan(b)/(48/cos(b))
    geared(g,STEEL,24,4,6,22,36,helix=20,slices=6,bevel=.38)
    geared(g,STEEL,24,4,26,42,36,phase=angle,helix=-20,slices=6,bevel=.38)
    g.sleeve(STEEL,0,0,36,45,22,26,.43,80)
    g.sleeve(BLACK,0,0,45,45.4,23.25,24.75,.13,80)
    keyed(g,STEEL,12,22.3,46,52)
    window_web(g,STEEL,22.15,36.36,14,34,6,4.24,pi/6)
    g.sleeve(BRONZE,0,0,22.1,23.76,34,37,.52,72)
    for i in range(6):
        x,y=polar(29, i*tau/6)
        g.sleeve(BRONZE,x,y,0,4.01,34,35.35,.29,28)
        g.screw(x,y,35.35,3.19,BLACK,1.46)
    g.sleeve(BRONZE,0,0,16.16,21.17,46,46.76,.24,64)
    g.sleeve(BLACK,0,0,37.7,39,42,42.35,.12,92)
    markers(g,BRONZE,12,42.34,42,1.41)
    spin(g.finish(),1)
    complete()
