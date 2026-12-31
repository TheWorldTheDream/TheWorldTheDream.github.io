#!/usr/bin/env python3
"""Exterior landmarks of the Bund, built from OSM geometry and reviewed photographs.

Run with the Shapely/NumPy environment used for prepare_shanghai_osm.py.
Photographs inform proportions and materials; none are used as textures.
"""
from __future__ import annotations

import argparse
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, box, shape
from shapely.geometry.polygon import orient
from gltf_util import MeshBuilder, REPO_ROOT, write_glb
from build_region import LocalENU, RasterGrid, _ground_at_lonlat

REGION = REPO_ROOT / "asia/china/shanghai/shanghai/huangpu"
RAW = REPO_ROOT / "raw-sources/huangpu"
STACKS = {
    "peace-hotel-north": (2376366, 0.12, "和平饭店北楼", "Peace Hotel (Sassoon House)", 77.0),
    "customs-house": (178407318, -0.112, "江海关大楼", "Shanghai Custom House", 79.2),
    "hsbc-building": (2380996, -0.123, "汇丰银行大楼旧址", "Former HSBC Building", 55.0),
}
CUSTOMS_WINGS = [380339914, 380340023, 1197725294, 1197725298]
CUSTOMS_PAVILIONS = [178407323, 178407328, 178407330, 178407333]

def quad(material, points, normal=None):
    v = np.asarray(points, dtype=float)
    if normal is not None and np.dot(np.cross(v[1] - v[0], v[2] - v[0]), normal) < 0:
        v = v[::-1]
    u, w = np.linalg.norm(v[1]-v[0])/4, np.linalg.norm(v[3]-v[0])/4
    material.add_quad(*v, (0,0), (u,0), (u,w), (0,w))


def roof(material, poly, y):
    for tri in sh.get_parts(sh.constrained_delaunay_triangles(poly)):
        xz = np.asarray(tri.exterior.coords[:-1])
        if len(xz) != 3:
            continue
        p = np.column_stack((xz[:,0], np.full(3,y), xz[:,1]))
        if np.cross(p[1]-p[0], p[2]-p[0])[1] < 0:
            p = p[::-1]
        material.add_mesh(p, [0,1,2], uv=p[:, (0,2)] / 6)


def local_poly(feature, enu, angle):
    poly = shape(feature["geometry"])
    def coords(ring):
        result=[]
        for lon, lat in ring.coords:
            x, z=enu.to_xz(lon,lat)
            result.append((math.cos(angle)*x+math.sin(angle)*z, -math.sin(angle)*x+math.cos(angle)*z))
        return result
    return Polygon(coords(poly.exterior), [coords(hole) for hole in poly.interiors])


class Wall:
    """A facade in a local horizontal/vertical frame with true recessed reveals."""
    def __init__(self, a, b):
        self.a = np.array(a, dtype=float)
        line = np.array(b)-self.a
        self.length = np.linalg.norm(line)
        self.t = line / self.length
        self.n = np.array([self.t[1], -self.t[0]])
        self.normal = np.array([self.n[0],0,self.n[1]])

    def p(self,u,y,d=0):
        x,z=self.a+self.t*u+self.n*d
        return (x,y,z)

    def panel(self,m,u0,u1,y0,y1,d=0):
        quad(m,[self.p(u0,y0,d),self.p(u1,y0,d),self.p(u1,y1,d),self.p(u0,y1,d)],self.normal)

    def ledge(self,m,u0,u1,y0,y1,depth):
        self.panel(m,u0,u1,y0,y1,depth)
        quad(m,[self.p(u0,y1,0),self.p(u0,y1,depth),self.p(u1,y1,depth),self.p(u1,y1,0)],(0,1,0))
        quad(m,[self.p(u0,y0,0),self.p(u0,y0,depth),self.p(u1,y0,depth),self.p(u1,y0,0)],(0,-1,0))

    def jambs(self,m,u0,u1,y0,y1,depth):
        for u, sign in [(u0,1),(u1,-1)]:
            quad(m,[self.p(u,y0,0),self.p(u,y0,-depth),self.p(u,y1,-depth),self.p(u,y1,0)],np.array([self.t[0]*sign,0,self.t[1]*sign]))
        for y, sign in [(y0,1),(y1,-1)]:
            quad(m,[self.p(u0,y,0),self.p(u0,y,-depth),self.p(u1,y,-depth),self.p(u1,y,0)],(0,sign,0))


class Scene:
    def __init__(self):
        self.stone=MeshBuilder("mat_stone_travertine_warm",base_color=(.82,.83,.82,1))
        self.granite=MeshBuilder("mat_stone_granite_plaza",base_color=(.8,.82,.83,1))
        self.cap=MeshBuilder("mat_metal_anodized_silver",base_color=(.58,.68,.71,1))
        self.copper=MeshBuilder("mat_metal_anodized_silver",base_color=(.23,.71,.56,1))
        self.bronze=MeshBuilder("mat_metal_champagne_bronze",base_color=(.55,.48,.35,1))
        self.glass=MeshBuilder("mat_glass_clear_structural",base_color=(.42,.61,.71,1))
        self.roof=MeshBuilder("mat_concrete_architectural",base_color=(.64,.66,.68,1))
        self.terracotta=MeshBuilder("mat_roof_clay_tile_jiangnan",base_color=(1.00,.53,.35,1))
        self.dark=MeshBuilder("bund_dark_trim",base_color=(.09,.12,.13,1),metallic=.26,roughness=.52)
        self.led=MeshBuilder("mat_led_accent_primary",base_color=(.81,.73,.49,1),emissive=(1.,.56,.13))
        self.led_green=MeshBuilder("mat_led_accent_secondary",base_color=(.17,.68,.48,1),emissive=(.05,.75,.39))
        self.lamps=MeshBuilder("bund_warm_luminaires",base_color=(.87,.77,.55,1),emissive=(1.,.71,.36))
        self.builders=list(vars(self).values())

    def facades(self, poly, levels, pitch=3.2, base=-2.6, trim=.20):
        poly=orient(poly,sign=1)
        for ring_index, ring in enumerate([poly.exterior,*poly.interiors]):
            coords=list(ring.coords)
            for edge,(a,b) in enumerate(zip(coords,coords[1:])):
                w=Wall(a,b); n=max(1,round(w.length/pitch)); bay=w.length/n
                if base<levels[0]:
                    w.panel(self.granite,0,w.length,base,levels[0])
                for floor,(lo,hi) in enumerate(zip(levels,levels[1:])):
                    height=hi-lo
                    y0=lo+height*(.18 if floor==0 else .25)
                    y1=hi-height*.16
                    half=min(bay*.30,1.18)
                    if half<.26:
                        w.panel(self.stone,0,w.length,lo,hi)
                        continue
                    for j in range(n):
                        left,right=j*bay,(j+1)*bay
                        middle=(left+right)*.5
                        u0,u1=middle-half,middle+half
                        for x0,x1 in [(left,u0),(u1,right)]:
                            w.panel(self.stone,x0,x1,lo,hi)
                        w.panel(self.stone,u0,u1,lo,y0)
                        w.panel(self.stone,u0,u1,y1,hi)
                        w.jambs(self.stone,u0,u1,y0,y1,.42)
                        glass=self.lamps if (j*17+floor*11+edge*7)%7==0 else self.glass
                        w.panel(glass,u0,u1,y0,y1,-.43)
                        w.panel(self.bronze,middle-.055,middle+.055,y0,y1,-.37)
                        w.panel(self.bronze,u0,u1,(y0+y1)*.5-.045,(y0+y1)*.5+.045,-.37)
                        w.ledge(self.stone,u0-.12,u1+.12,y0-.12,y0+.04,.19)
                        if floor==0:
                            w.ledge(self.stone,u0-.11,u1+.11,y1,y1+.20,.15)
                    w.ledge(self.stone,0,w.length,lo,lo+.14,trim)
                    if floor==0 or floor==len(levels)-2:
                        w.ledge(self.stone,0,w.length,hi-.40,hi+.17,.48)
                        if ring_index == 0:
                            # Modelling the warm exterior graze lights under the projecting cornice.
                            w.ledge(self.led,0,w.length,hi-.35,hi-.29,.46)
                for j in range(n):
                    u=(j+.5)*bay
                    if bay>.95:
                        w.ledge(self.stone,u-.12,u+.12,levels[-1]+.12,levels[-1]+.48,.10)
                w.ledge(self.stone,0,w.length,levels[-1]+.48,levels[-1]+.68,.28)
        roof(self.roof,poly,levels[-1])
        roof(self.granite,poly,base)

    def cornice(self,poly,y,depth=.45,h=.30,lamp=True):
        for a,b in zip(orient(poly,sign=1).exterior.coords[:-1],orient(poly,sign=1).exterior.coords[1:]):
            w=Wall(a,b)
            w.ledge(self.stone,0,w.length,y,y+h,depth)
            if lamp: w.panel(self.led,0,w.length,y+.03,y+.08,depth+.015)

    def column(self,x,z,y0,height,radius,style="doric"):
        self.granite.add_box(x,y0+.22,z,radius*2.6,.44,radius*2.6)
        self.stone.add_cylinder(x,y0+.44,z,radius*1.23,radius*1.05,.45,16)
        self.stone.add_cylinder(x,y0+.89,z,radius,radius*.83,height-1.72,24)
        # Narrow flutes on the shaft and moulded rings at its ends.
        for k in range(20):
            a=2*math.pi*k/20
            self.stone.add_tube((x+radius*.93*math.cos(a),y0+.95,z+radius*.93*math.sin(a)),
                (x+radius*.76*math.cos(a),y0+height-.88,z+radius*.76*math.sin(a)),radius*.07,5)
        self.stone.add_cylinder(x,y0+height-.83,z,radius*.90,radius*1.24,.55,20)
        if style=="corinthian":
            for k in range(12):
                a=2*math.pi*k/12
                self.bronze.add_tube((x+radius*.91*math.cos(a),y0+height-.85,z+radius*.91*math.sin(a)),
                  (x+radius*1.23*math.cos(a+.12),y0+height-.25,z+radius*1.23*math.sin(a+.12)),radius*.14,6)
        self.stone.add_box(x,y0+height-.14,z,radius*2.65,.28,radius*2.65)

    def arch(self,x,z,y0,width,height,depth=.55):
        # Semicircular voussoirs above each true inset entry or opening.
        r=width*.5
        stem=height-r
        for s in (-1,1):
            self.stone.add_box(x,y0+stem/2,z+s*(r+.20),depth,stem,.40)
        self.glass.add_box(x-.22,y0+stem/2,z,.04,stem,width-.05)
        for i in range(14):
            a,b=i*math.pi/14,(i+1)*math.pi/14
            at=lambda rr,t:(y0+stem+rr*math.sin(t),z+rr*math.cos(t))
            yi,zi=at(r,a);yj,zj=at(r,b);yo,zo=at(r+.42,a);yp,zp=at(r+.42,b)
            quad(self.stone,[(x,yi,zi),(x,yj,zj),(x,yp,zp),(x,yo,zo)],(1,0,0))
            quad(self.stone,[(x-.45,yi,zi),(x-.45,yj,zj),(x,yj,zj),(x,yi,zi)])
            fan=np.array([(x-.45,y0+stem,z),(x-.45,yi,zi),(x-.45,yj,zj)])
            if np.cross(fan[1]-fan[0],fan[2]-fan[0])[0]<0:
                fan=fan[::-1]
            self.dark.add_mesh(fan,[0,1,2])
        self.led.add_box(x+.01,y0+.11,z,.03,.15,width+.5)

    def stack(self,x,z,w,d,y0,y1,material=None):
        (material or self.stone).add_box(x,(y0+y1)/2,z,w,y1-y0,d,cap_bottom=True)

    def stepped_roof(self,x,z,w,d,y0,y1,topw,topd,mat):
        bottom=[(x-w/2,z-d/2),(x+w/2,z-d/2),(x+w/2,z+d/2),(x-w/2,z+d/2)]
        top=[(x-topw/2,z-topd/2),(x+topw/2,z-topd/2),(x+topw/2,z+topd/2),(x-topw/2,z+topd/2)]
        for i in range(4):
            j=(i+1)%4
            a,b=bottom[i],bottom[j]
            n=Wall(a,b).normal
            quad(mat,[(a[0],y0,a[1]),(b[0],y0,b[1]),(top[j][0],y1,top[j][1]),(top[i][0],y1,top[i][1])],n)
        roof(mat,Polygon(top),y1)

    def stairs(self,x,z,width,y=.9):
        for i in range(6):
            self.granite.add_box(x+1.8-(i+1)*.26,y*(i+1)/12,z,2.5-(i+1)*.27,y*(i+1)/6,width)

    def crown_band(self,x,z,w,d,y,lamps=True):
        self.stack(x,z,w+.6,d+.6,y,y+.55,self.stone)
        if lamps:
            for side in (-1,1):
                self.led.add_box(x+side*(w/2+.34),y+.13,z,.05,.10,d+.58)
                self.led.add_box(x,y+.13,z+side*(d/2+.34),w+.58,.10,.05)
        for side in (-1,1):
            for xx in np.linspace(x-w/2+.35,x+w/2-.35,max(2,int(w/1.25))):
                self.stone.add_box(xx,y-.1,z+side*(d/2+.18),.19,.55,.30)

    def clock(self,cx,cz,y,r,halfspan,axis,sign):
        normal=np.array([sign,0,0]) if axis==0 else np.array([0,0,sign])
        center=np.array([cx,y,cz])+normal*(halfspan+.095)
        horizontal=np.array([0,0,-sign]) if axis==0 else np.array([sign,0,0])
        up=np.array([0,1,0])
        def p(i,rr,extra=0):
            angle=2*math.pi*i/60
            return center+horizontal*rr*math.sin(angle)+up*rr*math.cos(angle)+normal*extra
        pts=[center]+[p(i,r) for i in range(60)]
        indexes=[]
        for i in range(60):
            j=(i+1)%60
            tri=[0,i+1,j+1]
            if np.dot(np.cross(pts[i+1]-center,pts[j+1]-center),normal)<0: tri.reverse()
            indexes.extend(tri)
        self.lamps.add_mesh(pts,indexes)
        for i in range(60):
            j=(i+1)%60
            quad(self.bronze,[p(i,r+.23,.02),p(j,r+.23,.02),p(j,r-.10,.03),p(i,r-.10,.03)],normal)
            inner=r*(.73 if i%5==0 else .89)
            self.dark.add_tube(p(i,inner,.045),p(i,r*.94,.045),.055 if i%5 else .085,5)
        for i,rr,w in [(9,r*.66,.13),(41,r*.88,.085)]:
            self.dark.add_tube(center+normal*.085,p(i,rr,.085),w,8)
        self.bronze.add_tube(center-normal*.02,center+normal*.21,.17,12)

    def export(self,id,angle):
        matrix=np.array([[math.cos(angle),0,-math.sin(angle)],[0,1,0],[math.sin(angle),0,math.cos(angle)]],dtype=np.float32)
        for m in self.builders:
            for arr in m.positions: arr[:]=arr@matrix.T
            for arr in m.normals: arr[:]=arr@matrix.T
        out=REGION/"landmarks"/f"{id}.glb"
        out.parent.mkdir(parents=True,exist_ok=True)
        return write_glb(out,self.builders,scene_name=id)


def peace(scene,poly):
    scene.facades(poly,[0,4.8,9,13.4,17.8,22.2,26.6,31.0,35.1,39.0],pitch=3.25)
    # 2010 elevated river-facing photo confirms interrupted warm terracotta
    # roof strips along the long hotel block beside the open courtyards.
    for xx,zz,w,d in [(-45,-19,19,9),(-22,-19,19,9),(1,-19,19,9),(30,-19,17,9),
                      (-15,22.0,16,6)]:
        if poly.covers(box(xx-w/2,zz-d/2,xx+w/2,zz+d/2)):
            scene.stepped_roof(xx,zz,w,d,39.03,40.8,w-2.0,.40,scene.terracotta)
            scene.terracotta.add_box(xx,40.8,zz,w-1.8,.22,.30)
    # Main art-deco facade rises at the east end above the elongated courtyard block.
    x,z=63.0,-10.5
    for y0,y1,w,d in [(39,43.5,28,24),(43.5,50,25,21),(50,55.0,21,19)]:
        p=box(x-w/2,z-d/2,x+w/2,z+d/2)
        scene.facades(p,[y0,y1],pitch=3.1,base=y0)
        scene.crown_band(x,z,w,d,y1-.5)
    # Distinct green, square pyramidal roof, four standing seams per face.
    scene.stepped_roof(x,z,21,19,55,72.8,3.8,3.8,scene.copper)
    for s in (-1,1):
        for t in np.linspace(-.40,.4,9):
            for a,b in [((x+s*10.55,55.2,z+t*19),(x+s*1.94,72.8,z+t*3.8)),
                        ((x+t*21,55.2,z+s*9.55),(x+t*3.8,72.8,z+s*1.94))]:
                scene.copper.add_tube(a,b,.075,6)
        for t in np.linspace(-.4,.4,8):
            scene.led_green.add_box(x+s*10.45,55.21,z+t*19,.22,.42,.30)
            scene.led_green.add_box(x+t*21,55.21,z+s*9.45,.30,.42,.22)
    scene.stack(x,z,4.0,4.0,72.8,73.7)
    scene.facades(box(x-1.45,z-1.45,x+1.45,z+1.45),[73.7,75.9],pitch=1.45,base=73.7)
    scene.stack(x,z,3.5,3.5,75.9,76.4)
    scene.cap.add_cylinder(x,76.4,z,.15,.07,.6,12)
    # South main entrance faces East Nanjing Road along the irregular south edge.
    for side_x in [20,28,36]:
        scene.granite.add_box(side_x,.4,17.2,5,.8,1.4)
    # A street canopy and recessed decorated arched entries at the river face.
    for center in [-15,-5]:
        scene.arch(77,center,.1,3.2,4.3,.32)
    scene.cap.add_box(79,4.1,-10,3.6,.38,13.0)
    scene.led.add_box(80.49,3.86,-10,.10,.18,12.2)
    for px,pz in [(-34,-20),(10,-18),(-21,19)]:
        scene.stack(px,pz,4,5,39,40.5,scene.roof)
        scene.stack(px,pz,2.0,3.2,40.5,41.1,scene.cap)


def customs(scene,poly,parts):
    front=box(-11.75,-18.18,11.76,18.14)
    scene.facades(front,[0,5.6,11.2,16.8,21.5,26.2,30.9,36.2],pitch=3.55)
    # Rear L-shaped lower wings from mapped OSM footprint; courtyards left open.
    rear=sh.union_all([parts[i] for i in CUSTOMS_WINGS])
    for p in sh.get_parts(rear):
        if p.geom_type=="Polygon":
            scene.facades(p,[0,4.7,9.1,13.5,17.9,22.5],pitch=3.35)
    # The front corners have roof pavilions with pairs of dark vertical lights.
    for i in CUSTOMS_PAVILIONS:
        p=parts[i]
        scene.facades(p,[36.2,39.8,40.5],pitch=2.8,base=36.2)
        scene.cornice(p,40.15,.42,.30)
        # In the elevated Bund photo the corner pavilions have shallow
        # pale rounded hipped caps rather than bare rectangular parapets.
        a,b,c,d=p.bounds
        xx,zz=(a+c)*.5,(b+d)*.5
        w,dep=c-a,d-b
        scene.stepped_roof(xx,zz,w,dep,40.5,41.2,w*.86,dep*.86,scene.stone)
        scene.stepped_roof(xx,zz,w*.86,dep*.86,41.2,41.9,w*.62,dep*.62,scene.stone)
        scene.stepped_roof(xx,zz,w*.62,dep*.62,41.9,42.2,w*.31,dep*.31,scene.stone)
    # Four genuine deep freestanding Doric columns across the entrance portico.
    for z in (-5.7,-1.9,1.9,5.7):
        scene.column(13.0,z,.5,7.6,.48)
    scene.granite.add_box(13.2,8.1,0,2.8,.70,15.8)
    scene.stairs(13.9,0,13.5,1.0)
    for z in np.linspace(-14.8,14.8,9):
        scene.stack(12.2,z,.60,.68,11.3,30.6)
        scene.stone.add_box(12.2,30.85,z,.96,.6,1.02)
    # Successive clock tower stages, 43m above the 36.2m main block.
    cx,cz=6.5,-2.0
    scene.facades(box(cx-6.6,cz-6.0,cx+6.6,cz+6.0),[36.2,41,46.3],pitch=3.15,base=36.2)
    scene.crown_band(cx,cz,13.2,12,45.9)
    scene.facades(box(cx-5.0,cz-4.9,cx+5.0,cz+4.9),[46.45,51.8,57.1],pitch=2.5,base=46.45)
    scene.crown_band(cx,cz,10,9.8,56.9)
    scene.stack(cx,cz,9.2,9.2,57.45,65.9)
    for axis in (0,1):
        for s in (-1,1): scene.clock(cx,cz,61.75,2.55,4.6,axis,s)
    scene.crown_band(cx,cz,9.2,9.2,65.5)
    scene.stack(cx,cz,6.8,6.8,66.05,68.8)
    scene.facades(box(cx-2.5,cz-2.5,cx+2.5,cz+2.5),[68.8,73],pitch=2.5,base=68.8)
    scene.crown_band(cx,cz,5,5,72.7)
    scene.stepped_roof(cx,cz,5.1,5.1,73.25,76.5,2.8,2.8,scene.bronze)
    scene.cap.add_cylinder(cx,76.5,cz,.2,.1,2.7,10)


def hsbc(scene,poly):
    scene.facades(poly,[0,5,10.2,15.5,20.5,25.5,30.1,34],pitch=3.25)
    # Centered colonnade and three arched portals (external portico).
    x,z=30.8,1.5
    for offset in (-10,-5.4,-2.9,2.9,5.4,10):
        scene.column(x+1.2,z+offset,5.5,16.1,.70,"corinthian")
    for offset in (-5.8,0,5.8):
        scene.arch(x+.68,z+offset,.4,3,6,.45)
    scene.granite.add_box(x+1.4,5.27,z,3.7,.6,23.2)
    scene.granite.add_box(x+1.0,22.1,z,3.0,1.15,24.2)
    scene.stairs(x+2.5,z,19,1.2)
    # Long end bays have pilasters; a classic dentilled roof cornice.
    for zz in [-35,-30,-25,-20,20,25,30,35]:
        scene.stack(x+.18,zz,.6,.65,10.2,25.1)
    scene.cornice(poly,29.65,.65,.55)
    # Distinguishing central dome with polygonal drum, arched window drum and lantern.
    cx,cz=16.0,1.2
    r=10.6
    octagon=Polygon([(cx+r*math.cos(math.pi/8+2*math.pi*i/8),cz+r*math.sin(math.pi/8+2*math.pi*i/8)) for i in range(8)])
    scene.facades(octagon,[34,39.0,42],pitch=3.5,base=34)
    scene.stone.add_cylinder(cx,41.85,cz,r+.35,r+.35,.8,48)
    profile=[]
    for a in np.linspace(0,math.pi/2-.08,22):
        profile.append((r*math.cos(a),42.6+8.7*math.sin(a)))
    scene.stone.add_lathe(cx,cz,profile,segments=64,flip_winding=False)
    for i in range(12):
        a=i*math.pi/6
        points=[(cx+(rr+.08)*math.cos(a),y,cz+(rr+.08)*math.sin(a)) for rr,y in profile]
        scene.stone.add_polyline_tube(points,.105,6)
    scene.stone.add_cylinder(cx,51.0,cz,2.1,2.1,.7,24)
    for i in range(8):
        a=i*math.pi/4
        scene.column(cx+1.36*math.cos(a),cz+1.36*math.sin(a),51.7,1.8,.17,"corinthian")
    scene.cap.add_cylinder(cx,53.5,cz,2.0,1.4,.45,24)
    scene.bronze.add_cylinder(cx,53.95,cz,.15,.08,1.05,12)
    for i in range(18):
        a=i*math.tau/18
        scene.led.add_cylinder(cx+10.82*math.cos(a),42.3,cz+10.82*math.sin(a),.15,.15,.14,8)
    for xx,zz in [(-18,-26),(-12,27)]:
        scene.stack(xx,zz,3.2,4.4,34,35.6,scene.roof)
        scene.stack(xx,zz,2.0,2.9,35.6,36.1,scene.cap)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm-zip",type=Path,default=RAW/"osm/huangpu.zip")
    parser.add_argument("--ground-json",type=Path,default=RAW/"raster/ground.json")
    args=parser.parse_args()
    with zipfile.ZipFile(args.osm_zip) as src:
        data=json.loads(src.read(next(n for n in src.namelist() if n.endswith("/building.geojson"))))
    features={f["properties"]["osm_id"]:f for f in data["features"]}
    ground=RasterGrid(json.loads(args.ground_json.read_text()))
    entries=[]
    for id,(osm,angle,name,english,height) in STACKS.items():
        p=features[osm]["properties"]
        lon,lat=p["centroidLon"],p["centroidLat"]
        enu=LocalENU(lon,lat,0)
        poly=local_poly(features[osm],enu,angle)
        scene=Scene()
        ids=[osm]
        if id=="peace-hotel-north": peace(scene,poly)
        elif id=="hsbc-building": hsbc(scene,poly)
        else:
            ids+=CUSTOMS_WINGS+CUSTOMS_PAVILIONS+[178407326]
            customs(scene,poly,{i:local_poly(features[i],enu,angle) for i in ids})
        stats=scene.export(id,angle)
        print(id,stats)
        entries.append({
          "id":id,"name":name,"nameEn":english,"category":"civic" if osm!=2376366 else "hotel",
          "file":f"landmarks/{id}.glb","lon":lon,"lat":lat,
          "baseAltM":round(_ground_at_lonlat(ground,ground.arr,lon,lat)+.03,2),
          "yawDeg":0,"scale":1,"cutoutRadiusM":0,"replacesOsmIds":ids,
          "heightM":height,"author":"TheWorld Contributors (Codex)",
          "generator":"pipeline/build_shanghai_huangpu_landmarks.py","license":"CC-BY-4.0",
          "description":{"peace-hotel-north":"沙逊大厦，绿铜金字塔式塔冠、装饰艺术花岗石立面和长条形内院。",
                         "customs-house":"外滩13号，古典柱廊、逐层收分钟楼与四面镂刻钟面。",
                         "hsbc-building":"外滩12号，新古典主义花岗石银行总部、科林斯柱廊与鼓座穹顶。"}[id],
          "stats":{k:v for k,v in stats.items() if k in ("triangles","vertices","primitives","bytes")}
        })
    reg={"schemaVersion":"theworld.landmarks/v1","regionId":"asia/china/shanghai/shanghai/huangpu","landmarks":entries}
    (REGION/"landmarks/registry.json").write_text(json.dumps(reg,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
