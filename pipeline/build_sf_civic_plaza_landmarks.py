#!/usr/bin/env python3
"""Sculpt the actual Civic Center buildings, anchored to current OSM polygons.

Architectural dimensions, photos and plan/elevation references are documented
in each building dossier. Every façade consists of geometric openings, masonry
piers, entablatures, frames and recessed glazing; imagery is never embedded.
"""
from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path

import numpy as np
import shapely
from shapely.affinity import rotate,scale,translate
from shapely.geometry import shape
from shapely.geometry.polygon import orient

from gltf_util import MeshBuilder, REPO_ROOT, write_glb

REGION=REPO_ROOT/"north-america/united-states/california/san-francisco/civic-plaza"
FOOTPRINTS=REPO_ROOT/"raw-sources/san-francisco/civic-plaza/osm/civic-plaza.zip"
YAW=math.radians(-9.0)
COS,SIN=math.cos(YAW),math.sin(YAW)


class Model:
    def __init__(self, feature, name):
        self.feature=feature
        self.name=name
        p=feature["properties"]
        lon,lat=p["centroidLon"],p["centroidLat"]
        dx=111320*math.cos(math.radians(lat))
        g=shape(feature["geometry"])
        self.footprint=rotate(scale(translate(g,xoff=-lon,yoff=-lat),
                            xfact=dx,yfact=-110960,origin=(0,0)),-math.degrees(YAW),origin=(0,0))
        x0,z0,x1,z1=self.footprint.bounds
        self.cx=(x0+x1)/2
        self.cz=(z0+z1)/2
        self.w=x1-x0
        self.l=z1-z0
        self.stone=MeshBuilder("mat_stone_travertine_warm",base_color=(.88,.91,.93,1),metallic=.04)
        self.base=MeshBuilder("mat_stone_granite_plaza",base_color=(.74,.78,.81,1),metallic=.04)
        self.trim=MeshBuilder("mat_stone_travertine_warm",base_color=(.98,.98,.96,1),metallic=.04)
        self.shadow=MeshBuilder("mat_concrete_architectural",base_color=(.38,.39,.40,1),metallic=.02)
        self.glass=MeshBuilder("mat_glass_clear_structural",base_color=(.49,.57,.60,1))
        self.frame=MeshBuilder("mat_metal_anodized_silver",base_color=(.20,.23,.24,1))
        self.roof=MeshBuilder("mat_metal_anodized_silver",base_color=(.25,.30,.32,1))
        self.copper=MeshBuilder("mat_metal_anodized_silver",base_color=(.27,.46,.45,1))
        self.gold=MeshBuilder("mat_metal_champagne_bronze",base_color=(1,.83,.34,1))
        self.led=MeshBuilder("mat_led_accent_secondary",base_color=(1,.82,.52,1),emissive=(1,.65,.30))
        self.white=MeshBuilder("mat_led_accent_primary",base_color=(1,.94,.80,1),emissive=(.75,.70,.62))
        self.slots=[self.stone,self.base,self.trim,self.shadow,self.glass,self.frame,self.roof,self.copper,self.gold,self.led,self.white]

    @staticmethod
    def point(x,y,z):
        return (x*COS-z*SIN,y,x*SIN+z*COS)

    def box(self,mat,x,y,z,w,h,l,yaw=0):
        mat.add_box(*self.point(x,y,z),w,h,l,yaw=YAW+yaw,cap_bottom=True,uv_meter_tile=4)

    def cylinder(self,mat,x,y,z,r0,r1,h,segments=20):
        xx,_,zz=self.point(x,y,z)
        mat.add_cylinder(xx,y,zz,r0,r1,h,segments=segments)

    def tube(self,mat,a,b,r,segments=6):
        mat.add_tube(self.point(*a),self.point(*b),r,segments=segments)

    def quad(self,mat,a,b,c,d):
        span=max(.01,math.dist(a,b)/4)
        rise=max(.01,math.dist(a,d)/4)
        mat.add_quad(*(self.point(*p) for p in (a,b,c,d)),
                     (0,0),(span,0),(span,rise),(0,rise))

    def ring(self,mat,cx,cz,profile,segments=96):
        """Revolved solid surface with a piecewise profile, correctly wound."""
        for (r0,y0),(r1,y1) in zip(profile[:-1],profile[1:]):
            for k in range(segments):
                a=k*2*math.pi/segments;b=(k+1)*2*math.pi/segments
                low=(cx+r0*math.cos(a),y0,cz+r0*math.sin(a))
                high=(cx+r1*math.cos(a),y1,cz+r1*math.sin(a))
                high2=(cx+r1*math.cos(b),y1,cz+r1*math.sin(b))
                low2=(cx+r0*math.cos(b),y0,cz+r0*math.sin(b))
                if r1==0:
                    pts=np.array([self.point(*low),self.point(*high),self.point(*low2)])
                    mat.add_mesh(pts,np.array([0,1,2]),uv=np.array([[0,0],[.5,1],[1,0]]))
                elif r0==0:
                    pts=np.array([self.point(*low),self.point(*high),self.point(*high2)])
                    mat.add_mesh(pts,np.array([0,1,2]),uv=np.array([[.5,0],[0,1],[1,1]]))
                else:
                    self.quad(mat,low,high,high2,low2)

    def foundation(self):
        """Model the exact mapped footprint as a three-metre masonry skirt."""
        polygons=list(shapely.get_parts(self.footprint))
        for p in polygons:
            p=orient(p, sign=-1.0)
            for t in shapely.get_parts(shapely.constrained_delaunay_triangles(p)):
                xs=list(t.exterior.coords)[:3]
                # Negative signed XZ area is upward facing in Y-up ENU.
                signed=sum(xs[i][0]*xs[(i+1)%3][1]-xs[(i+1)%3][0]*xs[i][1] for i in range(3))
                if signed>0:xs.reverse()
                pts=np.array([self.point(x,.25,z) for x,z in xs])
                self.base.add_mesh(pts,np.array([0,1,2]),uv=pts[:,[0,2]]/4)
            for ring in [p.exterior,*p.interiors]:
                coords=list(ring.coords)
                for a,b in zip(coords[:-1],coords[1:]):
                    self.quad(self.base,(a[0],-2.8,a[1]),(b[0],-2.8,b[1]),(b[0],.25,b[1]),(a[0],.25,a[1]))

    def save(self,slug):
        write_glb(REGION/"landmarks"/(slug+".glb"),self.slots,self.name)


class Facade:
    """A straight façade in the local orthogonal civic street grid."""
    def __init__(self,model,x,z,width,side):
        self.m=model
        self.x,self.z,self.w=x,z,width
        self.tx,self.tz,self.nx,self.nz={
          "south":(1,0,0,1),"north":(-1,0,0,-1),
          "east":(0,-1,1,0),"west":(0,1,-1,0)}[side]
        self.angle=math.atan2(self.tz,self.tx)

    def p(self,u,y,d=0):
        return (self.x+self.tx*u+self.nx*d,y,self.z+self.tz*u+self.nz*d)

    def box(self,mat,u,y,d,w,h,t):
        self.m.box(mat,*self.p(u,y,d),w,h,t,yaw=self.angle)

    def quad(self,mat,a,b,c,d):
        self.m.quad(mat,self.p(*a),self.p(*b),self.p(*c),self.p(*d))

    def triangle(self,mat,a,b,c):
        pts=np.array([self.m.point(*self.p(*p)) for p in (a,b,c)])
        mat.add_mesh(pts,np.array([0,1,2]),uv=np.array([[.5,0],[1,1],[0,1]]))

    def column(self,u,y0,y1,d,r=.63):
        m=self.m;x,_,z=self.p(u,0,d)
        self.box(m.trim,u,y0+.12,d,r*2.65,.24,r*2.65)
        m.cylinder(m.trim,x,y0+.24,z,r*1.20,r*1.02,.35,24)
        m.cylinder(m.stone,x,y0+.59,z,r,r*.85,y1-y0-1.25,24)
        # Low relief flutes on the continuous shaft, real 3D slender edges.
        for k in range(8):
            a=2*math.pi*k/8
            p0=(x+r*.98*math.cos(a),y0+.66,z+r*.98*math.sin(a))
            p1=(x+r*.85*math.cos(a),y1-.66,z+r*.85*math.sin(a))
            m.tube(m.trim,p0,p1,.032,4)
        m.cylinder(m.trim,x,y1-.64,z,r*.88,r*1.20,.39,24)
        self.box(m.trim,u,y1-.13,d,r*2.62,.26,r*2.62)

    def band(self,y,h=.36,d=.10):
        self.box(self.m.trim,0,y,d,self.w+.18,h,.46)

    def windows(self,lower,upper,count,arched=False,lit=False,pier=.57):
        """Masonry wall, recessed glass, frames and semicircular arch voussoirs."""
        m=self.m
        bay=self.w/count
        width=bay*(1-pier)
        span=upper-lower
        y0=lower+(.48 if arched else span*.18)
        y1=upper-(.68 if arched else span*.19)
        h=y1-y0
        # Masonry piers and sill are real solid blocks; window glass sits
        # 0.54m back from the opening. Each aperture has reveal thickness.
        self.box(m.stone,0,(lower+y0)/2,-.45,self.w,y0-lower,.9)
        self.box(m.stone,0,(upper+y1)/2,-.45,self.w,upper-y1,.9)
        for i in range(count+1):
            u=-self.w/2+i*bay
            pw=bay*pier
            if i in (0,count):
                u+=pw/4 if i==0 else -pw/4
                pw/=2
            self.box(m.stone,u,(y0+y1)/2,-.45,pw,h,.9)
        for i in range(count):
            u=-self.w/2+(i+.5)*bay
            top=y1 if not arched else y1-width/2
            top=max(y0+.5,top)
            self.box(m.glass,u,(y0+top)/2,-.59,width,top-y0,.08)
            # Three-dimensional sill, jambs, mullions and transoms.
            for sign in (-1,1):
                self.box(m.trim,u+sign*(width/2+.045),(y0+top)/2,.04,.12,top-y0,.22)
                self.box(m.frame,u+sign*width*.25,(y0+top)/2,-.45,.055,top-y0,.09)
            self.box(m.frame,u,(y0+top)/2,-.45,.07,top-y0,.10)
            self.box(m.frame,u,y0+(top-y0)*.62,-.45,width,.075,.10)
            self.box(m.trim,u,y0-.035,.16,width+.30,.16,.55)
            if arched:
                radius=width/2
                ro=radius+.17
                # Avoid overshooting the top margin for shallow arched rows.
                for k in range(16):
                    a=k*math.pi/16;b=(k+1)*math.pi/16
                    x0=u+radius*math.cos(a);x1=u+radius*math.cos(b)
                    q0=top+radius*math.sin(a);q1=top+radius*math.sin(b)
                    self.triangle(m.glass,(u,top,-.54),(x0,q0,-.54),(x1,q1,-.54))
                    self.quad(m.trim,(x0,q0,.04),(u+ro*math.cos(a),top+ro*math.sin(a),.04),
                              (u+ro*math.cos(b),top+ro*math.sin(b),.04),(x1,q1,.04))
                    # Stone above the arched glass to rectangular bay top.
                    self.quad(m.stone,(u+ro*math.cos(a),top+ro*math.sin(a),-.08),
                              (u+ro*math.cos(a),upper-.01,-.08),
                              (u+ro*math.cos(b),upper-.01,-.08),(u+ro*math.cos(b),top+ro*math.sin(b),-.08))
                    if k%4==0:
                        a0=self.p(u,top,-.40);a1=self.p(x0,q0,-.40)
                        m.tube(m.frame,a0,a1,.05,4)
            if lit and i%3!=1:
                self.box(m.led,u,y0+.27,-.47,width*.76,.12,.08)

    def cornice(self,y):
        for offset,h,t in ((-.31,.25,.4),(0,.30,.72),(.30,.22,.50)):
            self.box(self.m.trim,0,y+offset,.12,self.w+.4,h,t)

    def big_opening(self,u,y0,top,width,depth=.11):
        """Tall arched entrance or window, modeled with stone voussoirs."""
        m=self.m;r=width/2
        glass_d=depth-.17
        self.box(m.glass,u,(y0+top)/2,glass_d,width,top-y0,.10)
        for s in (-1,1):
            self.box(m.trim,u+s*(r+.13),(y0+top)/2,depth+.14,.28,top-y0,.42)
            self.box(m.frame,u+s*r*.45,(y0+top)/2,glass_d+.085,.09,top-y0,.12)
        self.box(m.frame,u,y0+(top-y0)*.55,glass_d+.085,width,.12,.13)
        self.box(m.frame,u,(y0+top)/2,glass_d+.085,.12,top-y0,.13)
        for k in range(24):
            a=k*math.pi/24;b=(k+1)*math.pi/24
            p=(u+r*math.cos(a),top+r*math.sin(a),glass_d)
            q=(u+r*math.cos(b),top+r*math.sin(b),glass_d)
            self.triangle(m.glass,(u,top,glass_d),p,q)
            self.quad(m.trim,(u+r*math.cos(a),top+r*math.sin(a),depth+.19),
                (u+(r+.32)*math.cos(a),top+(r+.32)*math.sin(a),depth+.19),
                (u+(r+.32)*math.cos(b),top+(r+.32)*math.sin(b),depth+.19),
                (u+r*math.cos(b),top+r*math.sin(b),depth+.19))
            # Side reveal connects arch soffit to the recessed glazing.
            self.quad(m.stone,(u+r*math.cos(a),top+r*math.sin(a),glass_d),
                (u+r*math.cos(a),top+r*math.sin(a),depth+.19),
                (u+r*math.cos(b),top+r*math.sin(b),depth+.19),
                (u+r*math.cos(b),top+r*math.sin(b),glass_d))
        self.box(m.led,u,y0+.25,glass_d+.07,width*.67,.12,.07)

    def stair(self,width,depth,steps,height=.15):
        m=self.m
        for i in range(steps):
            self.box(m.base,0,(i+.5)*height,depth+(steps-i-.5)*.36,width,height,.72)
        for u in (-width/2+.55, width/2-.55):
            self.m.tube(m.frame,self.p(u,.80,depth+steps*.36),self.p(u,steps*height+.80,depth),.035)

    def pediment(self,w,y,high,d):
        m=self.m
        a=self.p(-w/2,y,d);b=self.p(w/2,y,d);c=self.p(0,y+high,d)
        pts=np.array([m.point(*v) for v in (a,b,c)])
        m.stone.add_mesh(pts,np.array([0,1,2]),uv=np.array([[0,0],[w/4,0],[w/8,high/4]]))
        for p,q in ((a,c),(c,b),(a,b)):
            m.tube(m.trim,p,q,.25,4)
        # Abstract sculptural relief masses within the stone triangle, not
        # a literal copy of the original figure carvings.
        for i in range(7):
            u=(i-3)*w/10
            h=high*(.66-.14*abs(i-3))
            if h>.15:
                x,_,z=self.p(u,0,d+.27)
                m.cylinder(m.trim,x,y+.25,z,.35,.30,h,10)


def faces(m,x,z,w,l):
    return {
       "north":Facade(m,x,z-l/2,w,"north"),
       "south":Facade(m,x,z+l/2,w,"south"),
       "east":Facade(m,x+w/2,z,l,"east"),
       "west":Facade(m,x-w/2,z,l,"west")}


def masonry(m,x,z,w,l,levels,bays):
    """Classical façade lines around an accurately scaled mass."""
    fs=faces(m,x,z,w,l)
    for side,f in fs.items():
        count=bays[0] if side in ("north","south") else bays[1]
        for y0,y1,kind in levels:
            f.windows(y0,y1,count,arched=(kind=="arch"),lit=True)
            f.band(y0,.27)
        f.cornice(levels[-1][1]+.05)
    return fs


def hip_roof(m,x,z,w,l,y0,y1,shrink=3.8,mat=None):
    mat=mat or m.roof
    outer=[(x-w/2,y0,z-l/2),(x+w/2,y0,z-l/2),(x+w/2,y0,z+l/2),(x-w/2,y0,z+l/2)]
    inner=[(x-w/2+shrink,y1,z-l/2+shrink),(x+w/2-shrink,y1,z-l/2+shrink),(x+w/2-shrink,y1,z+l/2-shrink),(x-w/2+shrink,y1,z+l/2-shrink)]
    for i in range(4):
        j=(i+1)%4
        m.quad(mat,outer[i],inner[i],inner[j],outer[j])
    m.box(mat,x,y1-.09,z,w-2*shrink,.18,l-2*shrink)
    # Standing seam joints on sloping roof, every ~1.2m.
    for side in faces(m,x,z,w,l).values():
        for u in np.linspace(-side.w/2+shrink,side.w/2-shrink,max(3,int(side.w/1.2))):
            a=side.p(float(u),y0+.045,-.02)
            b=side.p(float(u)*(side.w-2*shrink)/side.w,y1+.045,-shrink)
            m.tube(m.frame,a,b,.035,4)


def roof_equipment(m,x,z,y):
    for i in (-1,1):
        m.box(m.shadow,x+i*2,y+.62,z,3,1.25,2.2)
        for j in range(6):
            m.box(m.frame,x+i*2,y+1.27,z-1+j*.37,2.8,.10,.12)


def city_hall(f):
    m=Model(f,"San Francisco City Hall")
    m.foundation()
    x,z=m.cx,m.cz
    w,l=83.3,118.9
    # Real HABS office wing dimensions; porticoes and corner projections
    # extend toward the larger mapped footprint including stairs.
    fs=masonry(m,x,z,w,l,[(.4,7.05,"rect"),(7.05,15.0,"rect"),(15,22.8,"rect"),(22.8,28.1,"rect")],(15,21))
    for side,f in fs.items():
        n=15 if side in ("north","south") else 21
        for i in range(n+1):
            u=-f.w/2+(i+.5)*f.w/n
            if abs(u)<15 and side in ("east","west"):continue
            if abs(u)>f.w/2-1.3:continue
            f.column(u,7.1,22.3,.42,r=.47)
        f.cornice(22.65)
        f.band(27.9,.38)
        # Shallow balustrade above cornice attic.
        for u in np.arange(-f.w/2+.5,f.w/2,.72):
            f.box(m.trim,float(u),27.3,.15,.19,1.0,.30)
    # Portico faces east and west with six columns and triangular pediments.
    for s in (-1,1):
        px=x+s*(w/2+3.5)
        port=Facade(m,px,z,29.2,"east" if s==1 else "west")
        port.stair(32.4,1.0,5,.16)
        for u in (-12.2,-9.6,-3.7,3.7,9.6,12.2):
            port.column(u,6.9,22.35,0,r=.88)
        for i in (-1,0,1):
            port.big_opening(i*7.2,.75,4.7,3.8,depth=-2.5)
        port.box(m.stone,0,6.7,-1.8,29.2,.55,4)
        port.cornice(22.6)
        port.pediment(30.2,23.3,5.4,.19)
        port.box(m.roof,0,22.9,-2,29,.22,4.9)
        # Gold-toned uplights line the plinth and columns, visible by night.
        for u in (-11,-6,0,6,11):
            port.box(m.led,u,.76,.75,.27,.18,.55)
    # Genuine corner risalits in the surrounding Beaux-Arts wings.
    for sx in (-1,1):
        for sz in (-1,1):
            cx=x+sx*(w/2-5.0);cz=z+sz*(l/2-5.0)
            m.box(m.stone,cx,2.65,cz,12.1,5.2,13.0)
            m.box(m.trim,cx,22.9,cz,12.1,.8,13.0)
            m.box(m.roof,cx,27.25,cz,11.8,.45,12.0)
            for side in ("east" if sx>0 else "west","south" if sz>0 else "north"):
                fc=faces(m,cx,cz,12.1,13.0)[side]
                for u in (-3.4,0,3.4):fc.column(u,7.1,22.1,.16,.50)
    # Roof perimeter and four distinct light courts. These actual roof
    # openings remain uncovered and behind the viewer-visible perimeter.
    for sx in (-1,1):
        hip_roof(m,x+sx*(w/2-6),z,12,l,28.15,29.8,2.4,m.copper)
    for sz in (-1,1):
        hip_roof(m,x,z+sz*(l/2-6),w-24,12,28.15,29.8,2.4,m.copper)
    m.box(m.roof,x,28.15,z,w-22,.22,18)
    m.box(m.roof,x,28.15,z,17,.22,l-22)
    for sx in (-1,1):
        for sz in (-1,1):
            court_x=x+sx*17.5;court_z=z+sz*30.0
            m.box(m.shadow,court_x,16.1,court_z,16,.35,30)
            for u in (-1,1):
                Facade(m,court_x+u*8,court_z,30,"west" if u>0 else "east").windows(16.3,27.6,6,lit=False)
                Facade(m,court_x,court_z+u*15,16,"north" if u>0 else "south").windows(16.3,27.6,4,lit=False)
    # Tall square transition with four classical aedicules and pediments.
    tower=39.0
    tfs=masonry(m,x,z,tower,tower,[(28.1,39.4,"rect")],(5,5))
    for s,f in tfs.items():
        f.big_opening(0,30.5,35.6,8.5,depth=.2)
        f.pediment(15.6,39.5,3.5,.4)
    # Drum, isolated columns, round arches. HABS: dome diameter 86 ft
    # at 191 ft above ground = 26.21 m / 58.22 m.
    m.ring(m.stone,x,z,[(0,40),(16.0,40),(16.0,42.0),(14.9,43.2),(14.9,45.0),
                       (13.25,46.0),(13.25,57.1),(14.2,57.1),(14.2,58.2)],96)
    for i in range(16):
        a=2*math.pi*i/16
        px=x+13.27*math.cos(a);pz=z+13.27*math.sin(a)
        # The large openings are cut within stone colonnade's front faces.
        face=Facade(m,px,pz,4.35,"east")
        # For round wall use radial tangent/p normal computed directly.
        face.nx,face.nz=math.cos(a),math.sin(a)
        # Choose tangent giving outward-facing glass and stone normals.
        face.tx,face.tz=math.sin(a),-math.cos(a)
        face.angle=math.atan2(face.tz,face.tx)
        face.big_opening(0,46.8,51.8,2.3,.21)
        for u in (-1.55,1.55):
            face.column(u,46.0,56.8,.65,.48)
        face.box(m.led,0,46.8,.75,1.7,.12,.18)
        face.box(m.gold,0,54.9,.30,.26,.52,.15)
    # Lead-coated copper exterior dome and gilded ribs.
    dome=[(13.105,58.2168),(13.3,60),(13.25,62),(12.8,64.5),(11.9,67.3),(10.7,70.0),
          (9.1,72.5),(7.1,74.8),(4.9,76.6),(3.2,77.6)]
    m.ring(m.roof,x,z,dome,128)
    for i in range(16):
        a=2*math.pi*i/16
        for (r0,y0),(r1,y1) in zip(dome[:-1],dome[1:]):
            m.tube(m.gold if i%4==0 else m.frame,
                   (x+(r0+.10)*math.cos(a),y0,z+(r0+.10)*math.sin(a)),
                   (x+(r1+.10)*math.cos(a),y1,z+(r1+.10)*math.sin(a)),.11,6)
        a+=math.pi/16
        for k in range(3):
            rr=12.45-k*.12; yy=64+k*.30
            m.tube(m.gold,(x+rr*math.cos(a-.022),yy,z+rr*math.sin(a-.022)),
                   (x+rr*math.cos(a+.022),yy+.32,z+rr*math.sin(a+.022)),.07,6)
    # The real dome is floodlit at night. Low-profile accent geometry at
    # the springing and on gilded rib ornaments represents those highlights,
    # with selectable venue lighting colors rather than an emissive bitmap.
    m.ring(m.led,x,z,[(13.28,58.27),(13.32,58.36),(13.32,58.46)],96)
    for i in range(16):
        a=i*math.pi/8
        for (rr,y),(rr2,y2) in zip(dome[1:7],dome[2:8]):
            m.tube(m.led,(x+(rr+.16)*math.cos(a),y+.03,z+(rr+.16)*math.sin(a)),
                          (x+(rr2+.16)*math.cos(a),y2+.03,z+(rr2+.16)*math.sin(a)),.038,4)
    m.ring(m.gold,x,z,[(3.2,77.6),(3.8,78),(3.8,78.5),(3.2,79)],48)
    m.ring(m.stone,x,z,[(2.25,79),(2.25,85.3),(3.0,85.3),(3.0,85.8)],48)
    for i in range(8):
        a=i*math.pi/4;p=(x+2.8*math.cos(a),79,z+2.8*math.sin(a))
        m.cylinder(m.trim,p[0],79,p[2],.23,.21,6.1,12)
        m.cylinder(m.led,p[0],80.2,p[2],.12,.12,2.9,8)
    m.ring(m.led,x,z,[(3.02,85.28),(3.02,85.36)],48)
    m.ring(m.gold,x,z,[(2.8,85.8),(2.6,86.3),(1.5,88),(1.1,89.1),(.46,90.3),(.46,91.2),(.1,93.726)],48)
    m.save("san-francisco-city-hall")


def war_memorial(f,opera=False):
    m=Model(f,"War Memorial Opera House" if opera else "War Memorial Veterans Building")
    m.foundation()
    # The two 1932 east façades are twins; the opera house additionally
    # has an explicitly taller stage loft to the west.
    w,l=80.7,65.9
    x=m.footprint.bounds[2]-w/2-1.0 if opera else m.cx
    z=m.cz
    fs=faces(m,x,z,w,l)
    for side,f in fs.items():
        rows=[(.4,6.7,"arch"),(6.7,16.5,"arch"),(16.5,22.9,"rect")]
        n=11
        if side in ("east","west"):
            rows=[(.4,6.7,"arch"),(6.7,21.1,"arch"),(21.1,22.9,"rect")]
            n=7
        for a,b,kind in rows:
            f.windows(a,b,n,arched=(kind=="arch"),lit=True,
                      pier=.39 if side in ("east","west") and kind=="arch" else .57)
            f.band(a,.27)
        f.cornice(22.9)
    for side,f in fs.items():
        count=11 if side in ("north","south") else 7
        for i in range(count+1):
            u=-f.w/2+i*f.w/count
            if abs(u)>f.w/2-.8:continue
            if side in ("east","west"):
                f.column(u-.60,7.2,21.2,.65,.53)
                f.column(u+.60,7.2,21.2,.65,.53)
            else:
                f.box(m.trim,u,14.25,.15,.75,14.1,.45)
        f.cornice(22.3)
        f.band(23.4,.30)
    front=fs["east"]
    front.stair(48,1.0,5,.16)
    for i in range(-3,4):
        front.big_opening(i*7.0,.6,3.9,3.4,.07)
        front.box(m.led,i*7.0,.7,.55,.28,.18,.30)
    for i in range(-3,4):
        u=i*7.0+3.15
        px,_,pz=front.p(u,0,.46)
        front.box(m.frame,u,3.3,.47,.15,.65,.15)
        front.box(m.frame,u,3.77,.60,.59,.11,.59)
        front.box(m.led,u,4.10,.60,.36,.54,.36)
        m.cylinder(m.frame,px,4.37,pz,.37,.055,.37,8)
    # Cornice and dark standing-seam sloped roof, visible in 2016 dusk aerial.
    hip_roof(m,x,z,w,l,23.5,28.0,5.7,m.roof)
    m.box(m.shadow,x-4,27.5,z,20,.4,27)
    for i in (-1,1):
        for j in (-1,1):
            roof_equipment(m,x+i*12,z+j*14,28.05)
    if opera:
        # Opera fly tower is the only external mass difference noted by
        # the city landmark designation. Large arched rear scenery door.
        x2=x-w/2-4.5;w2=28.5;l2=53.8
        fs2=masonry(m,x2,z,w2,l2,[(.3,8,"rect"),(8,22.5,"rect")],(4,7))
        # Fly-tower upper part is largely blank stone/service wall.
        for side,f2 in fs2.items():
            f2.box(m.stone,0,32.45,-.35,f2.w,19.9,.9)
            f2.cornice(42.25)
        fs2["west"].big_opening(0,.4,7.2,7.2,.1)
        hip_roof(m,x2,z,w2,l2,42.4,44,2,m.roof)
        roof_equipment(m,x2,z,42.6)
        # Equipment boxes sit under highest roof rather than extending it.
    m.save("war-memorial-opera-house" if opera else "war-memorial-veterans-building")


def asian_museum(f):
    m=Model(f,"Asian Art Museum, former Main Library")
    m.foundation();x,z=m.cx,m.cz
    # The independently verified current outline is L-shaped, not a single
    # rectangular solid. This local orthogonal sketch retains its main
    # west block, narrower east extension and rear setback.
    perimeter=[(-53,-27.8),(-53,27.6),(39.8,27.6),(39.8,15.1),
               (52.8,15.1),(52.8,-11.2),(16.6,-11.2),
               (16.6,-15.7),(9.4,-15.7),(9.4,-25.6),(-36.7,-25.6),(-36.7,-27.8)]
    fs=[]
    for (u0,v0),(u1,v1) in zip(perimeter,perimeter[1:]+perimeter[:1]):
        du,dv=u1-u0,v1-v0
        width=math.hypot(du,dv)
        if width<3.5:
            m.box(m.stone,x+(u0+u1)/2,11.45,z+(v0+v1)/2,.65,22.9,width)
            continue
        side=("south" if du>0 else "north") if abs(du)>abs(dv) else ("west" if dv>0 else "east")
        f=Facade(m,x+(u0+u1)/2,z+(v0+v1)/2,width,side)
        fs.append((side,f))
        n=15 if side=="south" and width>80 else max(1,round(width/7))
        for y0,y1,kind in ((.4,6,"rect"),(6,19.4,"arch"),(19.4,22.6,"rect")):
            f.windows(y0,y1,n,arched=(kind=="arch"),lit=True)
            f.band(y0,.27)
        for i in range(n+1):
            u=-f.w/2+i*f.w/n
            if abs(u)>f.w/2-.6:continue
            f.box(m.trim,u,12.7,.20,.76,13.4,.55)
        if f.w>30:
            bay=f.w/n;ww=bay*.42
            for i in range(n):
                u=-f.w/2+(i+.5)*bay
                for row in range(6):
                    yy=7.0+row*1.36
                    for col in range(4):
                        uu=u-ww/2+col*ww/4
                        for a,b in (((uu,yy),(uu+ww/4,yy+1.36)),
                                    ((uu+ww/4,yy),(uu,yy+1.36))):
                            m.tube(m.trim,f.p(a[0],a[1],-.33),f.p(b[0],b[1],-.33),.043,4)
        f.cornice(19.6)
        f.cornice(22.8)
    front=next(f for side,f in fs if side=="west" and f.w>30)
    front.stair(19,1.6,8,.15)
    for j in (-1,0,1):front.big_opening(j*5.4,.8,4.7,3.0,.18)

    # Memorial Day 2020 aerial: the front and west edge are dark raised
    # mansards above a long exposed plant terrace. The west-central well
    # opens visibly below the upper roof; the second smaller equipment
    # enclosure sits to its east, against the irregular rear setback.
    hip_roof(m,x-6.6,z+22.1,92.8,10.7,23,25.8,2.8,m.roof)
    hip_roof(m,x-47.4,z-3.7,11.2,41.8,23,25.8,2.65,m.roof)
    m.box(m.roof,x-21.8,23.1,z-22.3,61.8,.24,6.5)
    m.box(m.roof,x-2.6,22.6,z+12.5,79.2,.28,8.0)
    m.box(m.roof,x+34.6,22.55,z+1.1,35.8,.28,24.8)
    m.box(m.roof,x+28.2,22.55,z+16.55,23.0,.28,3.4)
    # Open large light court; floor is intentionally ~6.5m below the
    # rim, with independently modeled internal stone walls and windows.
    court_x,court_z=x-22.7,z-5.0
    cw,cl=33.8,24.2
    m.box(m.shadow,court_x,16.35,court_z,cw,.35,cl)
    for side,ff in faces(m,court_x,court_z,cw,cl).items():
        # Face the interior by reversing the outward normal and tangent.
        ff.tx,ff.tz=-ff.tx,-ff.tz
        ff.nx,ff.nz=-ff.nx,-ff.nz
        ff.angle=math.atan2(ff.tz,ff.tx)
        ff.windows(16.55,19.8,max(3,round(ff.w/4)),lit=False,pier=.66)
        ff.windows(19.8,23.15,max(3,round(ff.w/4)),lit=False,pier=.63)
        ff.cornice(23.1)
    # Partial inset glazed canopy at the front edge of the light well,
    # visible below the rim rather than sealing the whole court.
    canopy_x,canopy_z,cw2,cl2=court_x,court_z+6.1,27.0,8.5
    m.box(m.glass,canopy_x,18.68,canopy_z,cw2,.15,cl2)
    for u in np.arange(canopy_x-cw2/2,canopy_x+cw2/2+.01,1.8):
        u=float(u)
        m.box(m.frame,u,18.83,canopy_z,.11,.20,cl2)
        m.tube(m.frame,(u,16.55,canopy_z-cl2/2),(u,18.75,canopy_z-cl2/2),.08,6)
    for v in np.arange(canopy_z-cl2/2,canopy_z+cl2/2+.01,1.7):
        m.box(m.frame,canopy_x,18.83,float(v),cw2,.20,.10)
    # Narrow stone service spine separates the light court from east
    # equipment court. A lower covered plant deck has a dark sloping roof.
    m.box(m.stone,x-3.95,20.05,z-5,3.6,5.8,24.2)
    m.box(m.roof,x-3.95,23.03,z-5,3.6,.216,24.2)
    eqx,eqz=x+7.5,z-4.6
    m.box(m.shadow,eqx,20.25,eqz,18.1,.3,21.7)
    for side,ff in faces(m,eqx,eqz,18.8,22.4).items():
        ff.box(m.stone,0,21.6,-.35,ff.w,2.7,.7)
        ff.cornice(23.0)
    hip_roof(m,eqx,eqz+5.6,16.6,8.4,21.3,22.8,2.4,m.roof)
    # Actual groups of pale HVAC boxes in rear east enclosure and in the
    # linear front trough, along with ducts, rails, and low service vents.
    for xx in (-2.5,2.7,7.8,12.9):
        for zz in (-10,-5.5):
            roof_equipment(m,x+xx,z+zz,20.45)
    for xx in (-32,-20,-7,10,29,36):
        roof_equipment(m,x+xx,z+12.7,22.76)
    for xx in (-30,-10,14,33):
        m.box(m.shadow,x+xx,23.1,z+16.2,7.3,.55,.85)
        m.box(m.frame,x+xx,23.42,z+16.2,7.0,.12,.50)
    for u in np.arange(-37,13,2.1):
        m.box(m.frame,x+float(u),23.28,z-18.6,.09,.75,.09)
    m.tube(m.frame,(x-37,23.65,z-18.6),(x+13,23.65,z-18.6),.045,6)
    m.save("asian-art-museum")


def library(f):
    m=Model(f,"San Francisco Main Library")
    m.foundation();x,z=m.cx,m.cz;w,l=106.0,56.8
    fs=faces(m,x,z,w,l)
    for side,f in fs.items():
        if side=="west":
            continue
        n=13 if side in ("north","south") else 8
        for y0,y1 in ((.4,5.0),(5,10.9),(10.9,17.2),(17.2,22.2)):
            f.windows(y0,y1,n,lit=True,pier=.56)
        f.cornice(22.3)
    # Larkin Street façade: four oversized central vertical bays under a
    # continuous granite cornice, flanked by a taller single bay each side.
    front=fs["west"]
    front.stair(22,1.0,4,.15)
    front.box(m.stone,0,20.6,-.40,l,3.2,.90)
    front.box(m.stone,0,4.6,-.40,l,1.15,.90)
    for u in (-26,-18,-10,0,10,18,26):
        front.box(m.stone,u,12.0,-.40,4.5,14.8,.90)
    for u in (-14.1,-4.7,4.7,14.1,-23.7,23.7):
        width=5.8 if abs(u)<20 else 4.8
        front.box(m.glass,u,12.1,-.53,width,12.4,.09)
        for j in (-1,0,1):
            front.box(m.frame,u+j*width/3,12.1,-.42,.10,12.4,.13)
        for y in np.arange(6.1,18.6,1.45):
            front.box(m.frame,u,float(y),-.40,width,.10,.16)
        # Distinct diamond lattice in the upper recessed glass as photographed.
        for i in range(3):
            start=u-width/2+i*width/3
            for k in range(3):
                yy=13.8+k*1.45
                for a,b in (((start,yy),(start+width/3,yy+1.45)),
                            ((start+width/3,yy),(start,yy+1.45))):
                    m.tube(m.frame,front.p(a[0],a[1],-.37),front.p(b[0],b[1],-.37),.045,4)
        front.box(m.trim,u,5.5,.14,width+.40,.4,.46)
        front.box(m.led,u,6.2,-.32,width*.76,.10,.13)
    for u in (-19,-9.4,0,9.4,19):
        front.column(u,6.1,18.35,.35,.54)
    for u in (-9.4,0,9.4):
        front.box(m.glass,u,2.3,-.30,3.6,3.5,.1)
        for x0 in (-1.1,0,1.1):front.box(m.frame,u+x0,2.3,-.19,.09,3.5,.11)
    front.cornice(22.3)
    m.box(m.roof,x,22.8,z,w-1,.18,l-1)
    for f in fs.values():f.band(23.1,.40)
    # Five-story atrium is 60 ft in diameter per the architect's project
    # profile, capped by a low glazed circular roof structure.
    atrium=[(9.144,23),(8.7,24.2),(7.1,25.2),(4.4,25.9),(0,26.2)]
    m.ring(m.glass,x,z,atrium,96)
    for i in range(24):
        a=i*2*math.pi/24
        for (r0,y0),(r1,y1) in zip(atrium[:-1],atrium[1:]):
            m.tube(m.frame,(x+r0*math.cos(a),y0+.05,z+r0*math.sin(a)),
                          (x+r1*math.cos(a),y1+.05,z+r1*math.sin(a)),.074,6)
    for rr,yy in atrium[1:-1]:
        m.ring(m.frame,x,z,[(rr-.055,yy+.02),(rr+.055,yy+.02),(rr+.055,yy+.12)],96)
    for sx in (-1,1):
        roof_equipment(m,x+sx*34,z,22.9)
    m.save("san-francisco-main-library")


def auditorium(f):
    m=Model(f,"Bill Graham Civic Auditorium")
    m.foundation();x,z=m.cx,m.cz;w,l=126.0,77.3
    fs=masonry(m,x,z,w,l,[(.4,6.6,"rect"),(6.6,13.5,"rect"),(13.5,22.6,"rect")],(17,11))
    # Front faces north with three monumental arched window bays centered
    # over the entrances and broad rusticated wings to either side.
    front=fs["north"]
    front.stair(43,1.0,4,.15)
    front.box(m.stone,0,22.0,.42,47.5,1.2,.70)
    front.box(m.stone,0,6.6,.40,47.5,.55,.72)
    for u in (-23.2,-7.0,7.0,23.2):
        front.box(m.stone,u,13.0,.42,4.0,12.4,.70)
    for k in (-1,0,1):
        u=k*14
        front.big_opening(u,7.4,14.1,9.2,.93)
        # Individually spaced tall grid mullions within the giant arches.
        for i in (-3,-2,-1,1,2,3):
            front.box(m.frame,u+i*1.25,11.8,.88,.085,8.4,.14)
        for yy in (9.4,12,14):
            front.box(m.frame,u,yy,.88,9.0,.10,.14)
        front.big_opening(u,.65,3.5,4.0,.70)
    for u in (-23.5,-7,7,23.5):
        front.column(u,6.5,22.2,1.1,.68)
    front.box(m.frame,0,4.9,2.8,42,.55,5.3)
    for u in (-19.8,-10,0,10,19.8):
        front.box(m.frame,u,2.45,4.8,.23,4.5,.23)
        front.box(m.led,u,4.56,3.65,1.7,.08,.34)
    front.cornice(23.15)
    for f in fs.values():
        f.band(6.4,.32)
        f.cornice(22.8)
    # Flat outer roof with an elevated OCTAGONAL central auditorium and
    # four mechanical penthouses, specifically confirmed by the city's
    # 2025 roof replacement scope.
    m.box(m.roof,x,23.1,z,w,.30,l)
    # Octagon slightly elongated: use local custom rings and up-facing cap.
    def octagon(wx,lz,y):
        a=wx/2;b=lz/2;c=10.3
        return [(x-a+c,y,z-b),(x+a-c,y,z-b),(x+a,y,z-b+c),(x+a,y,z+b-c),
                (x+a-c,y,z+b),(x-a+c,y,z+b),(x-a,y,z+b-c),(x-a,y,z-b+c)]
    r0=octagon(61,65,23.3);r1=octagon(61,65,29.8);r2=octagon(54,58,33.2)
    for a,b,mat in ((r0,r1,m.stone),(r1,r2,m.roof)):
        for i in range(8):m.quad(mat,a[i],b[i],b[(i+1)%8],a[(i+1)%8])
    pts=np.array([m.point(*v) for v in r2])
    m.roof.add_mesh(pts,np.array([i for j in range(1,7) for i in (0,j+1,j)]),uv=pts[:,[0,2]]/4)
    for sx in (-1,1):
        for sz in (-1,1):
            m.box(m.shadow,x+sx*19,34.8,z+sz*19,8.5,3.2,9)
            hip_roof(m,x+sx*19,z+sz*19,8.8,9.3,36.4,37,1.3,m.roof)
            for yy in np.arange(33.5,36,.32):
                m.box(m.frame,x+sx*23.3,yy,z+sz*19,.11,.13,8.1)
    m.save("bill-graham-civic-auditorium")


def earl_warren(f):
    m=Model(f,"Earl Warren Building, California Supreme Court")
    m.foundation();x,z=m.cx,m.cz;w,l=114.5,30.5
    fs=masonry(m,x,z,w,l,[(.4,5.7,"rect"),(5.7,11.6,"rect"),(11.6,21.6,"arch"),(21.6,25.0,"rect")],(19,5))
    # Main McAllister / Civic Center face: repetitive arched windows,
    # stone pilasters and taller emphasized central entry.
    front=fs["south"]
    front.stair(18,1.0,5,.14)
    for k in (-1,0,1): front.big_opening(k*4.3,.4,4.1,3.0,.15)
    for f in fs.values():
        count=19 if f.w>50 else 5
        for u in np.linspace(-f.w/2+2,f.w/2-2,count+1):
            f.box(m.trim,float(u),16.5,.19,.62,10.0,.45)
        f.band(5.5,.31);f.cornice(24.8)
    m.box(m.roof,x,25.18,z,w-.5,.30,l-.5)
    for xl in (-w*.32,0,w*.32):
        roof_equipment(m,x+xl,z,25.34)
    m.save("earl-warren-building")


if __name__=="__main__":
    REGION.joinpath("landmarks").mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(FOOTPRINTS) as archive:
        path=next(n for n in archive.namelist() if n.endswith("/building.geojson"))
        rows={f["properties"]["uid"]:f for f in json.loads(archive.read(path))["features"]}
    city_hall(rows["relation/7261820"])
    war_memorial(rows["way/32865161"],True)
    war_memorial(rows["way/32865757"])
    asian_museum(rows["way/24588037"])
    library(rows["way/24446086"])
    auditorium(rows["way/25759141"])
    earl_warren(rows["way/260137839"])
