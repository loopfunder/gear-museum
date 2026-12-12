"""Split Shaft Collar Clamp 25mm. Original exhibit by ~kestrel-workshop.

CC0 maintainer revision. Two opposing M6 cap screws occupy machined bores
in separate oxide-black steel jaws. All dimensions below are millimetres.
"""
import bpy
import bmesh
from math import pi, tau, sin, cos, asin, radians
from kit.lib.materials import load_material, apply_box_uv


R_BORE = 12.5
R_OUT = 22.5
WIDTH = 13
CHAMFER = .6
GAP = .3
SPOT_Y = 10.8
SCREW_X = 18.2
SCREW_Z = WIDTH / 2

BLACK = "oxide_black_steel"
STEEL = "machined_steel"
CHROME = "hardened_chrome"
BRASS = "brushed_brass"


def polar(r, a):
    return r*cos(a), r*sin(a)


def finish(name, verts, faces, materials, indices=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata([tuple(.001*c for c in p) for p in verts], [], faces)
    for material in materials:
        data.materials.append(load_material(material))
    if indices:
        for p,i in zip(data.polygons,indices):
            p.material_index = i
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    shade(ob)
    return ob


def shade(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if not e.is_manifold or not e.is_contiguous:
            raise ValueError("Open edge in "+ob.name)
        e.smooth = e.calc_face_angle() < radians(30)
    bm.to_mesh(ob.data)
    bm.free()
    apply_box_uv(ob.data, scale=80)
    ob.data.update()


def subtract(ob, cutter):
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("Mill", "BOOLEAN")
    mod.solver = "EXACT"
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def spindle(name, section, axis, n, finishes):
    """Turn a section about the shaft or one of the transverse screw axes.

    The third value on a station selects the finish reaching that station.
    Special stations mill a true six-sided socket or a fine straight knurl.
    """
    vertices, faces, colors = [],[],[]
    prev = None
    for station in section:
        r,t,color = station[:3]
        shape = station[3] if len(station)>3 else None
        ring = []
        for i in range(n if r else 1):
            a = tau*i/n
            radius = r
            if shape == "socket":
                radius /= cos((a+pi/6)%(pi/3)-pi/6)
            elif shape == "knurl":
                radius -= .14*(i%2)
            u,v = polar(radius,a)
            ring.append(len(vertices))
            if axis:
                vertices.append((axis*(SCREW_X+u),axis*t,SCREW_Z+v))
            else:
                vertices.append((u,v,t))
        if prev:
            for j in range(n):
                f = [prev[0]] if len(prev)==1 else [prev[j-1],prev[j]]
                f += [ring[0]] if len(ring)==1 else [ring[j],ring[j-1]]
                faces.append(f)
                colors.append(color)
        prev = ring
    return finish(name,vertices,faces,finishes,colors)


def shaft():
    # A relieved end, two parted witness grooves and a centre drill.
    spindle("k017_chrome_stub", [
        (0,0,0),(11.78,0,0),(12.49,.71,1),(12.49,24.6,0),
        (12.31,24.78,1),(12.31,25.15,2),(12.49,25.33,1),
        (12.49,30.8,0),(12.21,31.08,1),(12.21,31.7,3),(12.49,31.98,1),
        (12.49,33.8,0),(11.69,34.6,1),(10.25,34.6,0),(10.05,34.4,1),
        (9.7,34.4,2),(9.50,34.6,1),(3.6,34.6,0),(3.3,34.3,1),
        (1.55,31.27,0),(1.55,28.8,2),(0,27.91,2)
    ],0,120,[STEEL,CHROME,BLACK,BRASS])


def blank(direction, label):
    verts,faces,idx = [],[],[]
    n = 96
    # The 0.6 mm centre split stays flat all the way across the annulus.
    for r,z,mat in [(R_BORE+CHAMFER,0,0),(R_OUT-CHAMFER,0,0),
                    (R_OUT,CHAMFER,1),(R_OUT,2.08,0),(R_OUT-.18,2.26,1),
                    (R_OUT-.18,2.64,2),(R_OUT,2.82,1),(R_OUT,WIDTH-CHAMFER,0),
                    (R_OUT-CHAMFER,WIDTH,1),(R_BORE+CHAMFER,WIDTH,0),
                    (R_BORE,WIDTH-CHAMFER,1),(R_BORE,CHAMFER,0)]:
        start = len(verts)
        a0 = asin(GAP/r)
        for j in range(n+1):
            x,y = polar(r,a0+(pi-2*a0)*j/n)
            verts.append((direction*x,direction*y,z))
        if start:
            for j in range(start,start+n):
                faces.append([j-n-1,j-n,j+1,j])
                idx.append(mat)
    for i in range(n):
        faces.append([start+i,start+i+1,i+1,i])
        idx.append(1)
    for j in (0,n):
        faces.append(list(range(j,len(verts),n+1)))
        idx.append(0)
    return finish("k017_jaw_"+label,verts,faces,[BLACK,STEEL,BRASS],idx)


def number(ob,side):
    """Mill the nominal bore into each jaw face with a 0.14 mm pocket."""
    path = [(-1.48,1.72),(-1.22,2.08),(1.18,2.08),(1.48,1.78),(1.48,.34),
            (1.12,0),(-.86,-.65),(-.86,-1.48),(1.48,-1.48),(1.48,-2.08),
            (-1.48,-2.08),(-1.48,-.51),(-1.15,-.15),(.86,.55),(.86,1.48),(-1.48,1.48)]
    for d in (-1,1):
        # The second mirrored path forms the 5.
        poly = [(side*(d*2.03-d*x),side*(17.36-y)) for x,y in path]
        n = len(poly)
        vs = [(x,y,h) for h in (WIDTH-.14,WIDTH+1) for x,y in poly]
        fs = [list(range(n)),list(range(n,2*n))]
        fs += [[k,(k+1)%n,(k+1)%n+n,k+n] for k in range(n)]
        subtract(ob,finish("engraver",vs,fs,[BLACK]))
    for p in ob.data.polygons:
        if abs(p.center.z*1000-WIDTH+.14)<.0001:
            p.material_index = 2


def assembly(side, label):
    jaw = blank(side,label)
    # Extend the spot face into solid stock without clipping the shaft seat.
    front = [(0,-1,0),(3.18,-1,0),(3.18,SPOT_Y-.32,0),(3.5,SPOT_Y,0),
             (5.34,SPOT_Y,0),(5.34,23,0),(0,23,0)]
    rear = [(0,-6.9,0),(3.05,-5.4,0),(3.05,-.75,0),(3.5,-.3,0),
            (3.5,1,0),(0,1,0)]
    for face,axis in ((front,side),(rear,-side)):
        subtract(jaw,spindle("mill",face,axis,48,[BLACK]))
    number(jaw,side)
    shade(jaw)
    # Recess across flats 5 mm, 3.3 mm deep. The knurl stays within Ø10.
    cap = [(0,-5,0),(2.52,-5,0),(3,-4.52,0),(3,SPOT_Y,0),
           (4.74,SPOT_Y,0),(5,11.06,0),(5,11.47,0),(5,11.61,1,"knurl"),
           (5,15.79,1,"knurl"),(5,15.93,1),(5,16.34,0),(4.54,16.8,0),
           (3.12,16.8,1),(2.5,16.58,0,"socket"),(2.5,13.5,2,"socket"),(0,12.08,2)]
    spindle("k017_M6_"+label,cap,side,96,[CHROME,STEEL,BLACK])


def build_part():
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 1
    shaft()
    assembly(1,"north")
    assembly(-1,"south")
