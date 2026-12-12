"""Planetary Epicyclic Gear Stage (12T / 3x12T / 36T). Original exhibit by ~gear-kit-smith.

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
    # Root relief keeps the 12T planet clear of the internal tooth tip.
    fillet -= .016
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


def annulus_teeth(g, mat, z, module, radius, low, high, phase=0, trim=0):
    """An internal involute narrows towards the tip, on the smaller radius."""
    pr = module*z/2
    tip = pr-module+trim
    root = pr+1.25*module
    a = radians(20)
    base = pr*cos(a)
    outline = []
    flank = []
    for i in range(7):
        r = root+(tip-root)*i/6
        p = acos(min(1,base/r))
        half = (pi/2-.047)/z+tan(p)-p-tan(a)+a
        flank.append((r,half))
    for k in range(z):
        t = phase+tau*k/z
        outline.extend(polar(r,t-w) for r,w in flank)
        outline.extend(polar(r,t+w) for r,w in reversed(flank))
    lip = inset(outline,-.27)
    rows = [[g.point(x,y,w) for x,y in loop] for w,loop in
            ((low,lip),(low+.27,outline),(high-.27,outline),(high,lip))]
    for i in range(3):
        g.stitch(mat,rows[i],rows[i+1])
    # Step the outer casing separately from the involute samples.
    outside = [polar(radius, atan2(y,x)) for x,y in lip[::7]]
    a,b = [[g.point(x,y,w) for x,y in outside] for w in (low,high)]
    g.stitch(mat,a,b)
    for edge,outer in [(rows[0],a),(rows[-1],b)]:
        for j in range(2*z):
            points = [edge[(7*j+k)%len(lip)] for k in range(8)]
            g.face(mat,points+[outer[(j+1)%(2*z)],outer[j]])


def ring_frame():
    g = Casting("k007_ring_housing")
    g.sleeve(BLACK,0,0,0,76,0,1.75,.47,96)
    g.sleeve(IRON,0,0,0,78,1.75,6.5,.84,96)
    g.sleeve(BRASS,0,0,75.5,78.12,3.2,4.3,.21,96)
    annulus_teeth(g,IRON,36,3,63.2,6.5,36,trim=.35)
    g.turn(IRON,0,0,[(62.85,6.5),(68.7,6.5),(68.7,9),(67.1,10.6),
           (67.1,29.5),(68,30.4),(68,35.4),(67.4,36),(62.85,36)],96)
    g.sleeve(BLUE,0,0,67,67.5,17.2,19.1,.21,96)
    g.sleeve(STEEL,0,0,59,66.68,36,37.3,.27,108)
    g.sleeve(BRASS,0,0,59.67,60.74,37.3,37.57,.1,108)
    for i in range(6):
        x,y=polar(72.65,tau*i/6)
        g.screw(x,y,6.5,3.45,STEEL)
        u,v=polar(63.6,tau*i/6+pi/6)
        g.screw(u,v,37.3,1.97,BLACK)
    g.sleeve(STEEL,0,0,0,7,6.5,43.5,.56,48)
    g.screw(0,0,43.5,4.85,BLACK)
    return g.finish()


def spider():
    g = Casting("k007_carrier_spider")
    g.sleeve(STEEL,0,0,7.18,13.25,6.5,12,.47,48)
    for i in range(3):
        t = tau*i/3
        x,y=polar(36,t)
        channel = [(11,-6.4),(36,-9.25),(36,9.25),(11,6.4)]
        g.stamp(BLUE,rotate(channel,t),0,0,7.15,11.25,.54)
        g.sleeve(BLUE,x,y,0,9.45,7.15,12,.33,36)
        g.sleeve(STEEL,x,y,0,6.46,12,37.5,.47,36)
        g.sleeve(BLACK,x,y,6.46,8.52,35.8,36.56,.22,32)
        g.screw(x,y,37.5,4.4,STEEL)
    return g.finish()


def build_part():
    start_display()
    ring_frame()
    carrier = spider()
    spin(carrier,1)
    sun = Casting("k007_sun_gear")
    geared(sun,STEEL,12,3,13,34,11.2,bevel=.28)
    sun.sleeve(STEEL,0,0,7.14,11.5,12,38,.41,48)
    sun.sleeve(BLUE,0,0,7.14,11.93,38,39.46,.25,48)
    markers(sun,BLACK,6,13.05,34,.87)
    spin(sun.finish(),4)
    # Planet angle is relative to the carrier. World speed is -2 turns.
    for i in range(3):
        loc = (*polar(36,tau*i/3),0)
        gear = Casting("k007_planet_"+str(i+1),loc).plane("Z",loc)
        geared(gear,BRASS,12,3,13,34,9.1,phase=pi/12,bevel=.28)
        gear.sleeve(BRASS,0,0,6.62,9.4,12,35.8,.37,40)
        markers(gear,STEEL,6,11.6,34,1.21,pi/12)
        planet = gear.finish()
        planet.parent = carrier
        spin(planet,-3)
    complete()
