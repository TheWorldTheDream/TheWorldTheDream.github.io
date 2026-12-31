#!/usr/bin/env python3
"""Original photo- and LiDAR-referenced Pier 39 landmark geometry.

The simplified X/Z outlines below are extracted from the frozen 2026-12-26
OSM polygons (way IDs recorded with each building). All positions are local
ENU Y-up metres; foundation skirts extend into the surveyed pier deck.
See the region's building dossiers for reference photos and source limitations.
"""
from math import atan2, cos, sin, pi, ceil
from pathlib import Path

import numpy as np
from shapely import constrained_delaunay_triangles, delaunay_triangles
from shapely.geometry import MultiPoint, Point, Polygon, box as rect
from shapely.geometry.polygon import orient

from gltf_util import MeshBuilder, write_glb

OUT = Path(__file__).resolve().parents[1] / "north-america/united-states/california/san-francisco/pier-39/landmarks"

# Actual source polygons, rounded to 0.1 m after sub-metre simplification.
# Anchor locations are the centroid of the unsimplified polygon, not a POI.
AQUARIUM = [(-25.9,-6.7),(-25.4,-10.1),(-18.0,-9.0),(-14.3,-35.2),(-7.0,-38.4),(-6.5,-36.9),(1.4,-35.6),(1.7,-37.6),(6.5,-36.8),(5.4,-28.4),(17.8,-1.3),(20.3,-2.4),(23.5,4.1),(18.8,6.3),(21.7,12.5),(23.1,12.7),(22.2,18.5),(18.0,18.2),(15.9,32.3),(13.0,31.8),(11.6,36.0),(-6.5,32.7),(-7.5,29.3),(-6.5,28.6),(-14.1,11.4),(-17.1,12.6),(-20.4,5.4),(-18.5,-5.6)]
FOG = [(-12.7,12.3),(-8.0,-17.7),(13.4,-14.4),(9.6,9.6),(7.0,9.2),(5.7,17.4),(3.7,18.7),(-9.3,16.7),(-8.7,12.9)]
BUILDING_M = [(-31.8,-5.2),(-26.5,-19.9),(-10.3,-25.9),(-11.5,-28.9),(-5.1,-31.8),(8.0,-26.9),(11.6,-19.2),(12.7,-19.5),(23.7,6.8),(21.4,8.0),(22.8,14.0),(20.4,20.4),(13.6,23.3),(17.3,32.4),(5.5,37.8),(-4.7,34.4),(-9.3,25.2),(-5.7,23.6),(-7.2,20.2),(3.5,15.5),(0.1,7.6),(-6.9,5.1),(-11.9,-6.6),(-19.3,-3.4),(-18.5,-1.8),(-24.7,0.8),(-29.8,-1.1)]


def material(name, color=(1,1,1,1), **kwargs):
    return MeshBuilder(name, base_color=color, **kwargs)


def polygon(points):
    p = orient(Polygon(points), sign=1.0)
    if not p.is_valid:
        raise ValueError("Invalid landmark outline")
    return p


class Edge:
    def __init__(self, a, b):
        self.a = np.array(a, dtype=float)
        displacement = np.asarray(b, dtype=float) - self.a
        self.length = float(np.linalg.norm(displacement))
        self.tangent = displacement / self.length
        self.normal = np.array([self.tangent[1], -self.tangent[0]])
        self.yaw = atan2(self.tangent[1], self.tangent[0])

    def point(self, along, y, offset=0):
        x,z = self.a + along*self.tangent + offset*self.normal
        return float(x), float(y), float(z)

    def panel(self, mesh, x0, x1, y0, y1, depth=0):
        if x1-x0 < 0.0001 or y1-y0 < 0.0001:
            return
        u=(x1-x0)/4;v=(y1-y0)/4
        mesh.add_quad(self.point(x0,y0,depth),self.point(x0,y1,depth),
                      self.point(x1,y1,depth),self.point(x1,y0,depth),
                      (0,0),(0,v),(u,v),(u,0))

    def bar(self, mesh, along, y, width, height, depth, offset=0):
        if min(width,height,depth)<=0.0001:
            return
        x,y,z=self.point(along,y,offset)
        mesh.add_box(x,y,z,width,height,depth,yaw=self.yaw,uv_meter_tile=4)

    def beam(self, mesh, x0,x1,y, radius, depth=0, segments=6):
        mesh.add_tube(self.point(x0,y,depth),self.point(x1,y,depth),radius,segments)


def edges(p):
    coords=list(p.exterior.coords)
    return [Edge(a,b) for a,b in zip(coords,coords[1:])]


def cap(mesh, p, height, down=False):
    """Triangulate the original outline, preserving concave corners."""
    for t in constrained_delaunay_triangles(p).geoms:
        if t.area < 1e-7:
            continue
        a=np.asarray(t.exterior.coords[:3],dtype=np.float32)
        h=np.array([height(x,z) if callable(height) else height for x,z in a],dtype=np.float32)
        vertices=np.column_stack((a[:,0],h,a[:,1]))
        if (np.cross(vertices[1]-vertices[0],vertices[2]-vertices[0])[1] < 0) != down:
            vertices=vertices[[0,2,1]]
        mesh.add_mesh(vertices,np.array([0,1,2]),uv=vertices[:,[0,2]]/4)


def plate(mesh, p, y0,y1):
    cap(mesh,p,y1)
    cap(mesh,p,y0,down=True)
    for e in edges(p):
        e.panel(mesh,0,e.length,y0,y1)


def siding(e, wall, trim, u0,u1,y0,y1, relief=True):
    e.panel(wall,u0,u1,y0,y1)
    if relief and u1-u0>.35 and y1-y0>.32:
        # Narrow overlapping timber clapboard courses; model only visible solid
        # panels, never place a strip across a recessed glass opening.
        for y in np.arange(y0+.24,y1-.04,.29):
            e.bar(wall,(u0+u1)/2,y,u1-u0,.11,.054,.018)


def recessed_bay(e, wall, frame, glass, u0,u1,y0,y1, depth=.38, horizontal=2):
    e.panel(glass,u0,u1,y0,y1,-depth)
    for along,swap in [(u0,False),(u1,True)]:
        q=[e.point(along,y0),e.point(along,y0,-depth),e.point(along,y1,-depth),e.point(along,y1)]
        wall.add_quad(*(q[::-1] if swap else q))
    wall.add_quad(e.point(u0,y0),e.point(u1,y0),e.point(u1,y0,-depth),e.point(u0,y0,-depth))
    wall.add_quad(e.point(u0,y1,-depth),e.point(u1,y1,-depth),e.point(u1,y1),e.point(u0,y1))
    # True, deep, perimeter casing and mullions, with meter-scale glass UVs.
    for x in (u0+.035,u1-.035):
        e.bar(frame,x,(y0+y1)/2,.085,y1-y0,.15,-depth+.08)
    for y in (y0+.04,y1-.04):
        e.bar(frame,(u0+u1)/2,y,u1-u0,.085,.15,-depth+.08)
    for x in np.linspace(u0,u1,max(2,horizontal+1))[1:-1]:
        e.bar(frame,float(x),(y0+y1)/2,.075,y1-y0,.11,-depth+.07)
    if y1-y0>1.5:
        e.bar(frame,(u0+u1)/2,y1-.50,u1-u0,.07,.11,-depth+.07)
    e.bar(frame,(u0+u1)/2,y0-.065,u1-u0+.12,.12,.20,-.04)


def retail_facade(p,wall,frame,glass,lights, floors, bay_spacing, balcony_edges=(), low_window_height=2.5, skip_edges=()):
    for i,e in enumerate(edges(p)):
        if i in skip_edges:
            continue
        if e.length<.65:
            e.panel(wall,0,e.length,0,floors[-1])
            continue
        n=max(1,int(round(e.length/bay_spacing)))
        width=e.length/n
        for j in range(len(floors)-1):
            base,top=floors[j:j+2]
            if width<1.5 or e.length<2.0:
                siding(e,wall,frame,0,e.length,base,top)
                continue
            sill=base+(.28 if j==0 else .60)
            head=top-(.60 if j==0 else .45)
            if j==0:
                head=min(head,sill+low_window_height)
            for b in range(n):
                a=b*width;c=(b+1)*width
                pier=min(.30,width*.15)
                u0=a+pier;u1=c-pier
                siding(e,wall,frame,a,c,base,sill)
                siding(e,wall,frame,a,c,head,top)
                siding(e,wall,frame,a,u0,sill,head)
                siding(e,wall,frame,u1,c,sill,head)
                recessed_bay(e,wall,frame,glass,u0,u1,sill,head,depth=.40,horizontal=3 if width>3.2 else 2)
                # Projecting wood structural posts and sills.
                e.bar(frame,a+.10,(base+top)/2,.17,top-base,.20,.065)
                if j==0 and b%3==1:
                    e.bar(lights,(a+c)/2,head+.14,.25,.105,.19,.075)
            e.bar(frame,e.length/2,top-.10,e.length,.18,.23,.06)
        if i in balcony_edges:
            balcony(e,wall,frame,lights,0,e.length,floors[1],.95)


def balcony(e, deck, rail, lamps, x0,x1,y,width=.9):
    if x1-x0<1.4:
        return
    e.bar(deck,(x0+x1)/2,y-.12,x1-x0,.24,width,width/2)
    for at in np.arange(x0+.15,x1-.05,.46):
        e.bar(rail,float(at),y+.51,.075,1.02,.075,width-.08)
    e.beam(rail,x0,x1,y+1.04,.045,width-.08,8)
    e.beam(rail,x0,x1,y+.16,.035,width-.08,6)
    for at in np.arange(x0+.4,x1-.3,2.1):
        e.bar(rail,float(at),y-1.15,.15,2.3,.18,width-.15)
        # Diagonal knee brace below projecting boardwalk.
        rail.add_tube(e.point(float(at),y-1.0,.06),e.point(float(at),y-.24,width-.15),.075,6)
    for at in np.arange(x0+1.2,x1-.4,4.2):
        e.bar(lamps,float(at),y-.23,.28,.085,.18,width-.27)


def hip_roof(mesh, trim, p, eave, rise, run, pitch_grid=2.3):
    """Hipped roof approximation from the real footprint and roof photos.

    Sample the distance field inside the outline, triangulate its piecewise
    planar hips, and retain the flatter central ridge/mechanical area visible
    in the NAIP aerial photograph.
    """
    outline=p.exterior
    samples=[]
    for e in edges(p):
        for t in np.linspace(0,e.length,max(2,ceil(e.length/1.3)+1)):
            samples.append(tuple(e.a+t*e.tangent))
    xmin,zmin,xmax,zmax=p.bounds
    for x in np.arange(xmin+.4,xmax,pitch_grid):
        for z in np.arange(zmin+.4,zmax,pitch_grid):
            if p.contains(Point(float(x),float(z))):
                samples.append((float(x),float(z)))
    def h(x,z):
        return eave+rise*min(1.0,Point(float(x),float(z)).distance(outline)/run)
    for triangle in delaunay_triangles(MultiPoint(samples)).geoms:
        clipped=triangle.intersection(p)
        polygons=clipped.geoms if clipped.geom_type=="MultiPolygon" else [clipped]
        for q in polygons:
            if q.geom_type=="Polygon" and q.area>1e-6:
                cap(mesh,q,h)
    for e in edges(p):
        e.bar(trim,e.length/2,eave-.025,e.length,.16,.15,.06)
        e.beam(trim,0,e.length,eave-.17,.062,.075,8)
    return h


def hvac(roof, metal, dark, p, centers, elevation):
    """Representative rooftop ventilation hardware from the visible clusters."""
    for x,z,w,d in centers:
        if not p.buffer(-.55).contains(Point(x,z)):
            continue
        y=elevation(x,z)
        metal.add_box(x,y+.56,z,w,.82,d,cap_bottom=True,uv_meter_tile=3)
        dark.add_box(x,y+1.00,z,w+.08,.10,d+.08)
        for s in (-1,1):
            for k in range(7):
                metal.add_box(x,y+.27+.087*k,z+s*d/2,.87*w,.045,.045)
        for side in (-1,1):
            fans=2 if w>2.1 else 1
            for f in range(fans):
                xx=x+((f+.5)/fans-.5)*w*.78
                rr=min(d*.28,w/(fans*3.2))
                dark.add_cylinder(xx,y+1.05,z,rr,rr,.055,24)
                for angle in np.linspace(0,2*pi,12,endpoint=False):
                    metal.add_tube((xx,y+1.12,z),(xx+rr*.9*cos(angle),y+1.12,z+rr*.9*sin(angle)),.019,4)


# Single-stroke original geometric lettering for geographic identification.
# No business logos or source-photo pixel data are included.
LETTERS={
    'A':[(0,0,0.5,1),(.5,1,1,0),(.22,.43,.78,.43)],
    'B':[(0,0,0,1),(0,1,.75,1),(.75,1,1,.76),(1,.76,.75,.52),(.75,.52,0,.52),(.75,.52,1,.28),(1,.28,.72,0),(.72,0,0,0)],
    'E':[(1,1,0,1),(0,1,0,0),(0,.52,.78,.52),(0,0,1,0)],
    'F':[(1,1,0,1),(0,1,0,0),(0,.52,.8,.52)],
    'G':[(1,.83,.75,1),(.75,1,.25,1),(.25,1,0,.75),(0,.75,0,.25),(0,.25,.25,0),(.25,0,1,0),(1,0,1,.50),(1,.50,.55,.50)],
    'H':[(0,0,0,1),(1,0,1,1),(0,.5,1,.5)],
    'I':[(.5,0,.5,1),(.15,1,.85,1),(.15,0,.85,0)],
    'L':[(0,1,0,0),(0,0,1,0)],
    'V':[(0,1,.5,0),(1,1,.5,0)],
    'C':[(1,.9,.75,1),(.75,1,.25,1),(.25,1,0,.75),(0,.75,0,.25),(0,.25,.25,0),(.25,0,.75,0),(.75,0,1,.1)],
    'M':[(0,0,0,1),(0,1,.5,.4),(.5,.4,1,1),(1,1,1,0)],
    'O':[(.24,0,.76,0),(.76,0,1,.24),(1,.24,1,.76),(1,.76,.76,1),(.76,1,.24,1),(.24,1,0,.76),(0,.76,0,.24),(0,.24,.24,0)],
    'P':[(0,0,0,1),(0,1,.76,1),(.76,1,1,.75),(1,.75,.76,.53),(.76,.53,0,.53)],
    'Q':[(.24,0,.76,0),(.76,0,1,.24),(1,.24,1,.76),(1,.76,.76,1),(.76,1,.24,1),(.24,1,0,.76),(0,.76,0,.24),(0,.24,.24,0),(.64,.29,1,-.08)],
    'R':[(0,0,0,1),(0,1,.76,1),(.76,1,1,.75),(1,.75,.76,.53),(.76,.53,0,.53),(.5,.53,1,0)],
    'S':[(1,1,.25,1),(.25,1,0,.78),(0,.78,.25,.52),(.25,.52,.75,.52),(.75,.52,1,.28),(1,.28,.75,0),(.75,0,0,0)],
    'T':[(0,1,1,1),(.5,1,.5,0)],
    'U':[(0,1,0,.25),(0,.25,.25,0),(.25,0,.75,0),(.75,0,1,.25),(1,.25,1,1)],
    'Y':[(0,1,.5,.48),(1,1,.5,.48),(.5,.48,.5,0)],
    '3':[(0,1,.82,1),(.82,1,1,.78),(1,.78,.58,.52),(.58,.52,1,.25),(1,.25,.8,0),(.8,0,0,0)],
    '9':[(1,0,1,.76),(1,.76,.75,1),(.75,1,.25,1),(.25,1,0,.75),(0,.75,.25,.52),(.25,.52,1,.52)],
}


def lettering(e,mesh,text,center,y,height,offset):
    unit=height*.65
    stride=unit*1.36
    origin=center+(len(text)-1)*stride/2+unit/2
    for i,char in enumerate(text):
        for x0,y0,x1,y1 in LETTERS.get(char,[]):
            u=origin-i*stride
            p0=e.point(u-x0*unit,y+y0*height,offset)
            p1=e.point(u-x1*unit,y+y1*height,offset)
            mesh.add_tube(p0,p1,height*.055,6)


def gable(e,wall,trim,roof,center,width,y,rise,projection):
    """A genuine pitched projecting pediment and eave, not a facade texture."""
    a=center-width/2;b=center+width/2
    front=e.point(center,y+rise,projection);left=e.point(a,y,projection);right=e.point(b,y,projection)
    wall.add_mesh(np.array([left,front,right]),np.array([0,1,2]))
    for side in (a,b):
        roof.add_quad(e.point(side,y,0),e.point(side,y,projection),front,e.point(center,y+rise,0))
        trim.add_tube(e.point(side,y+.02,projection+.025),e.point(center,y+rise+.02,projection+.025),.085,8)
    e.bar(trim,center,y-.04,width,.13,.19,projection)


def port(e,blue,metal,dark,glass,u,y,r):
    # Build a recessed round opening surrounded by solid wall to a rectangular
    # aperture; the ring, glazing, flange and bolts are all actual geometry.
    sides=40;inner=r*.79;outer=r;depth=-.36
    for k in range(sides):
        a=2*pi*k/sides;b=2*pi*(k+1)/sides
        def q(t,rr,d):return e.point(u+rr*cos(t),y+rr*sin(t),d)
        def square(t):
            cr=cos(t);sr=sin(t);t0=r*1.18/max(abs(cr),abs(sr));return q(t,t0,0)
        blue.add_quad(square(a),square(b),q(b,outer,0),q(a,outer,0))
        metal.add_quad(q(a,outer,0.045),q(b,outer,.045),q(b,inner,.09),q(a,inner,.09))
        dark.add_quad(q(a,inner,.085),q(b,inner,.085),q(b,inner,depth),q(a,inner,depth))
        v=np.array([e.point(u,y,depth),q(a,inner,depth),q(b,inner,depth)])
        if np.dot(np.cross(v[1]-v[0],v[2]-v[0])[[0,2]],e.normal)<0:v=v[[0,2,1]]
        glass.add_mesh(v,np.array([0,1,2]),uv=np.array([[.5,.5],[.5+.5*cos(a),.5+.5*sin(a)],[.5+.5*cos(b),.5+.5*sin(b)]]))
    for a in np.linspace(0,2*pi,14,endpoint=False):
        center=e.point(u+.91*r*cos(a),y+.91*r*sin(a),.095)
        outer=e.point(u+.91*r*cos(a),y+.91*r*sin(a),.17)
        dark.add_tube(center,outer,.049,12)


def aquarium():
    p=polygon(AQUARIUM)
    blue=material("mat_concrete_architectural",(.12,.38,.70,1))
    blue_dark=material("mat_concrete_architectural",(.055,.20,.40,1))
    white=material("mat_concrete_architectural",(.83,.85,.86,1))
    trim=material("mat_metal_anodized_silver",(.58,.62,.68,1))
    glass=material("mat_glass_clear_structural",(.54,.73,.87,1))
    concrete=material("mat_stone_granite_plaza",(.69,.69,.66,1))
    metal_dark=material("aquarium_dark_metal",(.09,.13,.18,1),metallic=.55,roughness=.42)
    blue_roof=material("aquarium_blue_panel_roof",(.15,.32,.57,1),metallic=.40,roughness=.55)
    roof=material("mat_concrete_architectural",(.47,.50,.54,1))
    lights=material("aquarium_luminaire",(1,.86,.62,1),emissive=(1,.72,.35))
    builders=[blue,blue_dark,white,trim,glass,concrete,metal_dark,blue_roof,roof,lights]
    plate(concrete,p,-2.6,0)
    front_edges=edges(p)
    # The south plaza front is the photograph's three porthole facade.
    front=min(front_edges,key=lambda e:abs(e.length-18.4)+3*(1-e.normal[1])+abs(e.point(e.length/2,0)[2]-34)*.1)
    for e in front_edges:
        if e is front:
            L=e.length;radius=1.16;span=2*radius*1.18
            centers=[.22*L,.5*L,.78*L]
            y=1.89;lower=y-radius*1.18;upper=y+radius*1.18
            e.panel(blue,0,L,0,lower)
            cursor=0
            for u in centers:
                e.panel(blue,cursor,u-span/2,lower,upper)
                port(e,blue,trim,metal_dark,glass,u,y,radius)
                cursor=u+span/2
            e.panel(blue,cursor,L,lower,upper)
            e.panel(blue,0,L,upper,4.65)
            lettering(e,white,"AQUARIUM OF THE BAY",L/2,3.68,.56,.055)
            e.panel(blue,0,L,6.35,8.0)
            # Two wide, true recessed industrial window groups above the portholes.
            windows=[(.10*L,.45*L),(.53*L,.88*L)]
            cursor=0
            for a,b in windows:
                e.panel(blue,cursor,a,4.65,6.35)
                recessed_bay(e,blue,metal_dark,glass,a,b,4.65,6.35,.42,8)
                cursor=b
            e.panel(blue,cursor,L,4.65,6.35)
            e.bar(concrete,L/2,7.37,L+.5,.44,2.05,.86)
            for u in np.arange(.2,L,.34):
                e.bar(trim,float(u),8.02,.058,1.25,.058,1.76)
            for u in np.arange(.2,L-.1,1.32):
                e.panel(glass,float(u),min(L,float(u+1.22)),7.72,8.63,1.73)
            e.beam(blue_dark,0,L,8.71,.067,1.77,8)
            for u in np.arange(1.4,L-.8,3.0):e.bar(lights,float(u),7.11,.30,.11,.32,1.1)
        else:
            # Mostly blank concrete aquarium enclosure; service louvers and
            # limited higher windows match the documented exterior.
            e.panel(blue,0,e.length,0,3.75)
            if e.length>5:
                groups=max(1,int(e.length/7.5))
                for i in range(groups):
                    a=i*e.length/groups;b=(i+1)*e.length/groups;c=(a+b)/2
                    width=min(1.75,(b-a)*.53)
                    e.panel(blue,a,c-width/2,3.75,5.3)
                    recessed_bay(e,blue,metal_dark,glass,c-width/2,c+width/2,3.75,5.3,.40,2)
                    e.panel(blue,c+width/2,b,3.75,5.3)
                    for h in np.arange(3.86,5.26,.085):
                        e.bar(metal_dark,c,float(h),width,.028,.09,-.27)
                        e.bar(trim,c,float(h)+.018,width,.018,.07,-.23)
            else:e.panel(blue,0,e.length,3.75,5.3)
            e.panel(blue,0,e.length,5.3,8.0)
            e.bar(blue_dark,e.length/2,7.88,e.length,.18,.20,.04)
    plate(blue_roof,p,7.96,8.12)
    # Standing seams on the exposed blue roof panels. Clip each seam to the
    # real roof boundary; the upper volume occludes the centre field.
    from shapely.geometry import LineString
    for x in np.arange(p.bounds[0]+.4,p.bounds[2],.28):
        clipped=LineString([(x,p.bounds[1]),(x,p.bounds[3])]).intersection(p.buffer(-.12))
        lines=list(clipped.geoms) if clipped.geom_type=="MultiLineString" else [clipped]
        for line in lines:
            if line.geom_type!="LineString" or line.length<.5:continue
            a,b=line.coords[0],line.coords[-1]
            blue_dark.add_tube((a[0],8.145,a[1]),(b[0],8.145,b[1]),.035,8)
    p_upper=p.buffer(-3.3,join_style=2).simplify(.75)
    # The central grey roof is raised above the surrounding blue-roofed wings.
    upper_parts=[p_upper] if p_upper.geom_type=="Polygon" else list(p_upper.geoms)
    for upper in upper_parts:
        upper=orient(upper,sign=1.0)
        if upper.area<10:continue
        for e in edges(upper):
            e.panel(white,0,e.length,8.12,10.04)
            e.panel(white,0,e.length,11.17,12.65)
            cursor=0
            for u in np.arange(2.3,e.length-1.4,4.4):
                e.panel(white,cursor,float(u-.68),10.04,11.17)
                recessed_bay(e,white,trim,glass,float(u-.68),float(u+.68),10.04,11.17,.36,3)
                cursor=float(u+.68)
            e.panel(white,cursor,e.length,10.04,11.17)
            e.bar(blue_dark,e.length/2,12.68,e.length,.23,.19,.04)
        # Sloping single-shed roof over the upper technical enclosure.
        def slope_height(x,z):return 12.74+0.61*(x+25)/50
        cap(roof,upper,slope_height)
        for e in edges(upper):
            q=[e.point(0,12.65),e.point(0,slope_height(*e.point(0,0)[::2])),e.point(e.length,slope_height(*e.point(e.length,0)[::2])),e.point(e.length,12.65)]
            white.add_quad(*q)
        hvac(roof,trim,metal_dark,upper,[(-6,-19,2.7,1.7),(1,-17,1.8,1.5),(2,11,2.3,1.6),(-1,18,1.4,1.4)],slope_height)
    # The wide stair runs at the east end of the plaza-facing building,
    # white treads separated by narrow nosings and blue hand rails.
    east=max((e for e in front_edges if e.normal[0]>.6 and e.point(e.length/2,0)[2]>15),key=lambda e:e.length)
    tread=.29;steps=29;h=.178;w=2.35
    for k in range(steps):
        u=east.length-.5-k*tread
        east.bar(concrete,u,(k+1)*h/2,tread+.01,(k+1)*h,w,w/2+.10)
        east.bar(trim,u,(k+1)*h+.02,.07,.035,w+.07,w/2+.10)
        for off in (.28,w/2,w):
            if k%2==0:east.bar(blue_dark,u,(k+1)*h+.50,.06,1.0,.06,off)
            if k%3==0:east.bar(trim,u,(k+1)*h+.51,.04,.97,.04,off+.06)
    for off in (.28,w/2,w):
        for delta in (.06,.46,1.02):
            trim.add_tube(east.point(east.length-.5,h+delta,off),east.point(east.length-.5-(steps-1)*tread,steps*h+delta,off),.041,12)
    # Small railings and service guardrails on the accessible lower terrace.
    for e in front_edges:
        if e is front or e.length<5:continue
        for u in np.arange(.2,e.length,.36):e.bar(trim,float(u),8.63,.055,1.0,.055,-.25)
        for y in (8.33,8.54,8.77,9.10):
            e.beam(trim,.1,e.length-.1,y,.033,-.25,8)
    return write_glb(OUT/'aquarium-of-the-bay.glb',builders,'Aquarium of the Bay')


def fog_harbor():
    p=polygon(FOG)
    siding_mat=material("fog_harbor_weathered_siding",(.38,.57,.69,1),roughness=.78)
    trim=material("mat_stone_travertine_warm",(.90,.86,.74,1))
    glass=material("mat_glass_clear_structural",(.58,.65,.64,1))
    wood=material("fog_harbor_deck",(.37,.265,.17,1),roughness=.85)
    roof=material("mat_concrete_architectural",(.37,.40,.40,1))
    foundation=material("mat_concrete_architectural",(.66,.65,.60,1))
    metal=material("mat_metal_anodized_silver",(.66,.67,.65,1))
    dark=material("fog_harbor_grille",(.10,.115,.13,1),metallic=.4,roughness=.55)
    lamps=material("fog_harbor_luminaire",(1,.83,.51,1),emissive=(1,.70,.30))
    red=material("fog_harbor_red_window_paint",(.58,.08,.06,1),roughness=.54)
    neon=material("mat_led_accent_secondary",(1,.16,.09,1),emissive=(1,.07,.025))
    builders=[siding_mat,trim,glass,wood,roof,foundation,metal,dark,lamps,red,neon]
    plate(foundation,p,-2.65,0)
    floors=[0,4.15,8.65]
    es=edges(p)
    retail_facade(p,siding_mat,trim,glass,lamps,floors,2.65,balcony_edges=[0,1,2],low_window_height=2.8)
    # Upper waterfront dining room has continuous tall glazing and a wood
    # boardwalk. Add the visible outer rail, patch of canopy and panel mouldings.
    marina=es[0]
    for at in np.arange(1.15,marina.length-.5,2.65):
        marina.bar(wood,float(at),4.15+.58,.095,1.15,.095,1.0)
    for i in [0,1,2]:
        e=es[i]
        for u in np.arange(.15,e.length-.1,.19):
            e.bar(wood,float(u),4.035,.17,.075,.92,.48)
            e.bar(wood,float(u),4.74,.05,1.12,.05,.96)
        for y in (4.25,5.27):e.beam(wood,0,e.length,y,.055,.96,8)
    # The promenade-facing upper entrance has three blue gables, white
    # raked trim and red-painted window casing in the exterior reference.
    entrance=es[2]
    span=entrance.length*.87;gw=span/3
    for at in [entrance.length/2-gw,entrance.length/2,entrance.length/2+gw]:
        gable(entrance,siding_mat,trim,roof,at,gw,8.48,1.12,.70)
        entrance.bar(trim,at,6.30,.24,4.28,.30,.55)
        entrance.bar(lamps,at,8.22,.24,.13,.23,.75)
    n=max(1,int(round(entrance.length/2.65)));bw=entrance.length/n
    for j in range(n):
        x0=j*bw+min(.30,bw*.15);x1=(j+1)*bw-min(.30,bw*.15)
        for x in (x0,x1):entrance.bar(red,x,6.48,.09,3.20,.15,-.26)
        for y in (4.80,8.15):entrance.bar(red,(x0+x1)/2,y,x1-x0,.09,.12,-.25)
    # Curved signboard silhouette with real painted timber and original plain
    # lettering. The photographed fish illustration is deliberately not copied.
    board_w=min(16.0,entrance.length-.7);u0=entrance.length/2-board_w/2;u1=entrance.length/2+board_w/2
    for a,b in zip(np.linspace(u0,u1,44)[:-1],np.linspace(u0,u1,44)[1:]):
        def crest(u):return 10.95+.53*(1-((u-entrance.length/2)/(board_w/2))**2)
        siding_mat.add_quad(entrance.point(a,9.65,-.30),entrance.point(a,crest(a),-.30),entrance.point(b,crest(b),-.30),entrance.point(b,9.65,-.30))
        trim.add_tube(entrance.point(a,crest(a),-.275),entrance.point(b,crest(b),-.275),.062,8)
    lettering(entrance,trim,"FOG HARBOR FISH HOUSE",entrance.length/2,10.19,.55,-.245)
    lettering(entrance,neon,"LIVE CRAB",entrance.length/2,6.86,.30,-.16)
    # Low, hipped shingle roof and central mechanical cluster as in NAIP.
    h=hip_roof(roof,metal,p,8.65,2.05,5.8,1.5)
    hvac(roof,metal,dark,p,[(3.5,1.5,2.6,1.65),(4.1,-3.3,2.2,1.5),(4.6,5,2.4,1.7),(1.3,9.8,1.6,1.1)],h)
    for x,z in [(-3.0,-5.0),(-3.5,8.0),(3,-10.5)]:
        if p.contains(Point(x,z)):
            y=h(x,z);dark.add_cylinder(x,y,z,.19,.19,.42,16)
            metal.add_cylinder(x,y+.42,z,.22,.22,.06,20)
    # A small roof hatch and shallow gutter profile.
    for e in es:
        if e.length>5:
            for u in np.arange(.8,e.length-.35,1.4):
                e.bar(trim,float(u),8.41,.13,.26,.25,.06)
    return write_glb(OUT/'fog-harbor-fish-house.glb',builders,'Fog Harbor Fish House')


def building_m():
    p=polygon(BUILDING_M)
    wall=material("pier_m_painted_wood_siding",(.57,.58,.54,1),roughness=.78)
    trim=material("mat_stone_travertine_warm",(.82,.78,.66,1))
    glass=material("mat_glass_clear_structural",(.58,.67,.71,1))
    timber=material("pier_m_weathered_timber",(.35,.25,.16,1),roughness=.83)
    roof=material("mat_concrete_architectural",(.36,.40,.43,1))
    foundation=material("mat_concrete_architectural",(.59,.60,.57,1))
    metal=material("mat_metal_anodized_silver",(.69,.70,.67,1))
    dark=material("pier_m_service_metal",(.16,.17,.16,1),metallic=.45,roughness=.55)
    warm=material("pier_m_luminaire",(1,.81,.50,1),emissive=(1,.67,.29))
    corrugated=material("mat_metal_anodized_silver",(.62,.65,.64,1))
    red=material("pier_m_entrance_red_awning",(.68,.07,.05,1),roughness=.56)
    blue=material("pier_m_entrance_blue_awning",(.075,.32,.54,1),roughness=.57)
    builders=[wall,trim,glass,timber,roof,foundation,metal,dark,warm,corrugated,red,blue]
    plate(foundation,p,-2.65,0)
    es=edges(p)
    # The three-storey source building is articulated as two full retail levels
    # with a partial roof/mezzanine zone. Upper glazing is grouped in bays.
    outer=[i for i,e in enumerate(es) if e.length>6 and (e.normal[0]>.4 or e.normal[1]<-.6)]
    special=[19,21,22]
    retail_facade(p,wall,trim,glass,warm,[0,4.20,8.55],3.05,balcony_edges=outer,low_window_height=2.6,skip_edges=special)
    # The documented Bubba Gump/Players entrance has corrugated sheet metal,
    # curved scalloped parapets and contrasting blue/red awnings.
    for i in special:
        e=es[i];L=e.length;count=max(1,round(L/2.5));w=L/count
        e.panel(corrugated,0,L,3.9,4.45)
        e.panel(corrugated,0,L,7.55,8.55)
        for j in range(count):
            u0=j*w+.27;u1=(j+1)*w-.27
            for a,b in ((j*w,u0),(u1,(j+1)*w)):
                e.panel(corrugated,a,b,0,3.9);e.panel(corrugated,a,b,4.45,7.55)
            e.panel(corrugated,u0,u1,0,.30);e.panel(corrugated,u0,u1,3.27,3.9)
            recessed_bay(e,corrugated,trim,glass,u0,u1,.3,3.27,.40,2)
            recessed_bay(e,corrugated,trim,glass,u0,u1,4.45,7.55,.42,3)
        # Lower strip canopy above the arcade and upper bay-window awning.
        for y,awning,dep in ((3.85,red,.98),(7.48,blue,.77)):
            awning.add_quad(e.point(0,y+.34,0),e.point(0,y,dep),e.point(L,y,dep),e.point(L,y+.34,0))
            e.bar(awning,L/2,y-.04,L,.13,.13,dep)
        # Raised scalloped facade above the pitched functional roof.
        def crest(u):
            t=(u/L)*2-1
            return 9.10+1.37*max(0,1-t*t)**.6
        rib_count=max(2,ceil(L/.14))
        samples=np.linspace(0,L,rib_count+1)
        for a,b in zip(samples[:-1],samples[1:]):
            corrugated.add_quad(e.point(a,7.55),e.point(a,crest(a)),e.point(b,crest(b)),e.point(b,7.55))
            e.bar(metal,(a+b)/2,(7.56+crest((a+b)/2))/2,.035,crest((a+b)/2)-7.56,.035,.055)
            trim.add_tube(e.point(a,crest(a),.04),e.point(b,crest(b),.04),.073,8)
        for u in np.arange(.65,L-.45,2.7):e.bar(warm,float(u),3.70,.27,.11,.20,.83)
    lettering(es[21],warm,"PIER 39",es[21].length/2,8.7,.65,.10)
    # Real corner articulation and projecting wood eaves, with timber posts
    # along the exterior dining galleries and the pier-level storefronts.
    for e in es:
        if e.length<3.5:continue
        for u in np.arange(.4,e.length-.25,2.6):
            e.bar(timber,float(u),2.03,.19,4.05,.24,.115)
        for u in np.arange(.35,e.length-.20,1.4):
            e.bar(trim,float(u),8.30,.13,.29,.26,.07)
    h=hip_roof(roof,metal,p,8.55,2.20,6.2,1.55)
    # Expanded central technical equipment court and lighter mechanical roofs,
    # visible as the pale strip down the centre of Building M on the aerial.
    equipment=[(-11,-15,3.5,2.0),(-5,-14,3.0,2.2),(1,-10,2.8,1.75),(8,-5,2.55,1.6),
               (10,0,3.5,1.7),(10,6,3.0,1.8),(6,10,2.2,1.8),(7,17,2.7,2.05),(7,26,2.4,1.5),(-1,30,2.2,1.45)]
    hvac(roof,metal,dark,p,equipment,h)
    for x,z in [(-20,-12),(3,-24),(15,3),(6,31)]:
        if p.contains(Point(x,z)):
            y=h(x,z);dark.add_cylinder(x,y,z,.17,.17,.60,16);metal.add_cylinder(x,y+.60,z,.25,.25,.09,16)
    # Small entry canopies in the inset plaza. Their beams and underside
    # warm lighting follow the existing timber vocabulary in the photos.
    for i in [19,21,22]:
        e=es[i];u=e.length/2;w=min(4.0,e.length-.35)
        if w<1:continue
        e.bar(timber,u,3.25,w,.19,1.02,.47)
        for at in (u-w/2+.12,u+w/2-.12):e.bar(trim,at,1.6,.14,3.2,.14,.85)
        e.bar(warm,u,3.12,w*.72,.08,.11,.70)
    return write_glb(OUT/'pier39-building-m.glb',builders,'Pier 39 Building M')


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    for build in (aquarium,fog_harbor,building_m):
        print(build.__name__,build(),flush=True)
