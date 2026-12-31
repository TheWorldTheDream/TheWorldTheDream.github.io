#!/usr/bin/env python3
"""Kirribilli Point public exteriors. Run from the repo root after preparing Sydney GIS.

python pipeline/build_sydney_kirribilli.py --all
The default rebuilds only these four models, the registry and reference records.
Building dimensions are in a local street-aligned frame, transformed to ENU on export.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb

ROOT = Path('oceania/australia/new-south-wales/sydney/kirribilli-point')
RAW = Path('raw-sources/sydney/kirribilli-point')
SRC = RAW / 'osm/kirribilli-point.zip'
REF = ROOT / 'building/references'
GEN = 'pipeline/build_sydney_kirribilli.py'
PI = math.pi
NORTH, EAST, SOUTH, WEST = PI, -PI/2, 0., PI/2


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def material(mid, color, **kw):
    return MeshBuilder(mid, material_id=mid, base_color=(*color,1), **kw)


class House:
    """One mesh per finish. Use solid wall finishes around modeled doors and windows."""
    def __init__(self):
        self.render = material('mat_concrete_architectural', (.98,.95,.84))
        self.stone = material('mat_stone_travertine_warm', (1,.91,.75))
        self.brick = material('mat_concrete_architectural', (.46,.145,.085))
        self.trim = material('mat_metal_anodized_silver', (1,.99,.96), metallic=.05)
        self.dark = material('mat_metal_anodized_silver', (.06,.095,.1), metallic=.3)
        self.green = material('mat_metal_anodized_silver', (.085,.28,.22), metallic=.14)
        self.glass = material('mat_glass_clear_structural', (.34,.5,.57), metallic=.58)
        self.roof = material('mat_metal_anodized_silver', (.24,.26,.30), metallic=.14)
        self.tile = material('mat_roof_clay_tile_jiangnan', (.99,.68,.53))
        self.base = material('mat_stone_granite_plaza', (.74,.70,.61))
        self.leaf = material('mat_foliage_canopy_lush', (.32,.56,.26))
        self.warm = MeshBuilder('mat_window_warm',base_color=(.15,.22,.28,1),metallic=.42,
                                roughness=.3,emissive=(.43,.235,.085))
        self.lamp = MeshBuilder('mat_led_accent_secondary',base_color=(1,.74,.38,1),
                                metallic=0,roughness=.6,emissive=(1,.59,.18))

    def finish(self, key, degrees):
        a=math.radians(degrees)
        rot=np.array([[math.cos(a),0,math.sin(a)],[0,1,0],[-math.sin(a),0,math.cos(a)]],np.float32)
        slots=[m for m in vars(self).values() if m.vertex_count]
        maximum=0
        for m in slots:
            m.positions=[v@rot for v in m.positions]
            m.normals=[v@rot for v in m.normals]
            maximum=max(maximum,float(np.vstack(m.positions)[:,1].max()))
        stat=write_glb(ROOT/f'landmarks/{key}.glb',slots,scene_name=key)
        print(key,stat['triangles'],'triangles',stat['bytes'],'bytes',len(slots),'primitives',flush=True)
        return stat,round(maximum,3)


class Face:
    """Local horizontal axis, height, outward depth. Positive depth projects from facade."""
    def __init__(self, scene, x, z, angle=0):
        self.s,self.x,self.z,self.a=scene,x,z,angle
        self.u,self.v=math.cos(angle),math.sin(angle)

    def p(self,u,y,d=0):
        return self.x+u*self.u-d*self.v,y,self.z+u*self.v+d*self.u

    def box(self,m,u,y,d,w,h,t):
        if min(w,h,t)>.0001:
            m.add_box(*self.p(u,y,d),w,h,t,yaw=self.a,cap_bottom=True,uv_meter_tile=2.5)

    def rod(self,m,a,b,r=.026,n=6):
        m.add_tube(self.p(*a),self.p(*b),r,segments=n)

    def lamp(self,u,h):
        self.box(self.s.dark,u,h,.13,.23,.39,.23)
        self.box(self.s.lamp,u,h,.235,.17,.27,.13)
        self.box(self.s.dark,u,h+.18,.21,.32,.06,.32)

    def opening(self,x,b,w,h,arched=False,door=False,shutters=False,fine=True):
        """Recessed multi-light windows with raised surrounds, deep sills and real radial fans."""
        s=self.s
        radius=w*.5 if arched else 0.
        y=b+h-radius
        jamb=s.trim
        lit=fine and (round(x*3+self.x*5+self.z*3+b*3)%5 in (1,3))
        self.box(s.warm if lit else s.glass,x,(b+y)/2,-.245,w,y-b,.053)
        for sign in (-1,1):
            self.box(jamb,x+sign*w/2,(b+y)/2,-.08,.098,y-b+.09,.36)
            self.box(jamb,x+sign*(w/2+.055),(b+y)/2,.035,.057,y-b+.13,.08)
        self.box(jamb,x,y,-.08,w+.10,.104,.37)
        self.box(s.stone,x,b,.035,w+.32,.13,.42)
        for i in range(1,4 if fine else 2):
            self.box(jamb,x+w*(i/(4 if fine else 2)-.5),(b+y)/2,-.197,
                     .063 if i==2 else .028,y-b,.052)
        for i in range(1,4 if fine else 3):
            self.box(jamb,x,b+(y-b)*i/(4 if fine else 3),-.189,w,.038,.054)
        if door:
            self.box(s.green,x,b+.34,-.145,w-.14,.62,.16)
            for a in (-.22,.22):
                self.box(s.dark,x+a*w,b+.32,-.053,w*.33,.37,.036)
            self.box(s.lamp,x,b+.97,-.04,.048,.19,.08)
        if shutters:
            for sign in (-1,1):
                ux=x+sign*(w*.68+.10)
                self.box(s.green,ux,(b+y)/2,.04,w*.34,y-b+.03,.094)
                for j in range(23):
                    self.box(s.green,ux,b+(j+.5)*(y-b)/23,.108,w*.32,.026,.071)
        if arched:
            for i in range(16):
                a,c=PI*i/16,PI*(i+1)/16
                def pt(theta,r,d):
                    return self.p(x+math.cos(theta)*r,y+math.sin(theta)*r,d)
                (s.warm if lit else s.glass).add_mesh(np.array([self.p(x,y,-.216),pt(a,radius,-.216),pt(c,radius,-.216)]),[0,1,2])
                jamb.add_quad(pt(a,radius+.082,.11),pt(c,radius+.082,.11),pt(c,radius,.11),pt(a,radius,.11))
                jamb.add_quad(pt(a,radius,.11),pt(c,radius,.11),pt(c,radius,-.22),pt(a,radius,-.22))
                jamb.add_tube(pt(a,.66*radius,-.17),pt(c,.66*radius,-.17),.02,5)
            for j in range(1,6):
                a=PI*j/6
                self.rod(jamb,(x,y,-.176),(x+radius*math.cos(a),y+radius*math.sin(a),-.176),.024)
        else:
            self.box(s.trim,x,y+.072,.08,w+.28,.07,.22)
        if fine:
            self.box(s.lamp,x,b+.065,-.172,w*.77,.038,.04)

    def row(self,mat,length,lo,hi,centres,w,h,bottom,arches=False,door=-1,fine=False,shutters=False):
        """Wall segments terminate at each opening. No glass decal on a flush wall."""
        start=-length/2
        for i,x in enumerate(centres):
            a,b=x-w/2,x+w/2
            sill=lo+.1 if i==door else bottom
            self.box(mat,(a+start)/2,(lo+hi)/2,-.155,a-start,hi-lo,.31)
            self.box(mat,x,(sill+lo)/2,-.155,w,sill-lo,.31)
            self.box(mat,x,(sill+h+hi)/2,-.155,w,hi-sill-h,.31)
            self.opening(x,sill,w,h,arches,i==door,shutters,fine)
            if arches:
                for j in range(14):
                    u0,u1=-math.cos(PI*j/14)*w/2,-math.cos(PI*(j+1)/14)*w/2
                    q=sill+h-w/2
                    top=sill+h+.005
                    mat.add_quad(self.p(x+u0,q+math.sin(PI*j/14)*w/2),self.p(x+u1,q+math.sin(PI*(j+1)/14)*w/2),
                                 self.p(x+u1,top),self.p(x+u0,top))
            start=b
        self.box(mat,(start+length/2)/2,(lo+hi)/2,-.155,length/2-start,hi-lo,.31)

    def rail(self,x,y,w,d,curved=False):
        s=self.s
        def pt(t,h):
            if curved:
                return (x-w/2*math.cos(t*PI),y+h,d*math.sin(PI*t)+.08)
            return (x+w*(t-.5),y+h,d)
        if curved:
            for i in range(16):
                a,b=pt(i/16,0),pt((i+1)/16,0)
                s.stone.add_mesh([self.p(x,y,0),self.p(*b),self.p(*a)],[0,1,2])
                s.stone.add_quad(self.p(*a),self.p(a[0],y-.13,a[2]),
                                 self.p(b[0],y-.13,b[2]),self.p(*b))
        else:
            self.box(s.stone,x,y-.067,d*.5,w+.10,.134,d+.10)
            for sign in (-1,1):
                self.box(s.stone,x+sign*w*.31,y-.20,d*.38,.12,.24,d*.75)
                self.box(s.dark,x+sign*w*.5,y+.92,d/2,.045,.05,d)
                for j in range(4):
                    self.box(s.dark,x+sign*w*.5,y+.46,j*d/4,.025,.92,.025)
        n=18 if curved else 12
        for i in range(n+1):
            self.rod(s.dark,pt(i/n,.02),pt(i/n,.94),.016,5)
            if i<n:
                self.rod(s.dark,pt(i/n,.94),pt((i+1)/n,.94),.032)
                self.rod(s.dark,pt(i/n,.08),pt((i+1)/n,.08),.02)


def box(m,x,z,w,d,lo,hi):
    m.add_box(x,(lo+hi)/2,z,w,hi-lo,d,cap_bottom=True,uv_meter_tile=3.0)


def solid(s,m,x,z,w,d,b,t,foundation=-2.6):
    box(s.base,x,z,w,d,foundation,b)
    box(m,x,z,w-.62,d-.62,b,t)


def hip(s,x,z,w,d,h,rise,mat=None):
    """Four planar slopes meet along the longer footprint axis."""
    m=mat or s.roof
    if d>w:
        angle=-PI/2; w,d=d,w
    else:angle=0
    f=Face(s,x,z,angle)
    p,q=w/2,d/2
    a,b,c,e=[f.p(u,h,v)for u,v in [(-p,q),(p,q),(p,-q),(-p,-q)]]
    l,r=f.p(-p+q,h+rise),f.p(p-q,h+rise)
    if abs(w-d)<.01:
        for u,v in ((a,b),(b,c),(c,e),(e,a)):
            m.add_mesh([u,v,l],[0,1,2])
    else:
        m.add_quad(a,b,r,l,(0,0),(w/4,0),((w-q)/4,q/4),(q/4,q/4))
        m.add_quad(c,e,l,r,(0,0),(w/4,0),((w-q)/4,q/4),(q/4,q/4))
        m.add_mesh([a,l,e,b,c,r],[0,1,2,3,4,5])
        s.trim.add_tube(l,r,.069,8)
    for u,v in ((a,l),(b,r),(c,r),(e,l)):
        m.add_tube(u,v,.082,8)
    box(m,x,z,w if not angle else d,d if not angle else w,h-.16,h)


def chimney(s,x,z,start,cap,pots=2):
    box(s.stone,x,z,.84,.58,start,cap)
    for wid,level in [(1.02,cap-.43),(1.09,cap-.17),(1.15,cap)]:
        box(s.trim,x,z,wid,wid*.79,level-.09,level)
    for i in range(pots):
        xx=x+(i-(pots-1)*.5)*.29
        s.brick.add_cylinder(xx,cap,z,.128,.092,.42,10)
        s.dark.add_cylinder(xx,cap+.38,z,.143,.143,.072,10)


def annexe(s,x,z,w,d,b,t,rows=1,foundation=-2.8):
    solid(s,s.stone,x,z,w,d,b,t,foundation)
    for side in range(4):
        length=(w if side%2==0 else d)
        n=max(1,int(length/3.5))
        a=side*PI/2
        f=Face(s,x-math.sin(a)*(d if side%2==0 else w)/2,z+math.cos(a)*(d if side%2==0 else w)/2,a)
        for k in range(rows):
            lo=b+(t-b)*k/rows;hi=b+(t-b)*(k+1)/rows
            f.row(s.stone,length,lo,hi,[(i+.5)*length/n-length/2 for i in range(n)],1.12,1.86,lo+.76)
        f.box(s.trim,0,t-.14,.06,length+.24,.18,.26)
    hip(s,x,z,w+.45,d+.45,t,1.26)


def admiralty(s):
    # OSM main colonnade runs along the 32.3 m south face and 21.5 m east face.
    solid(s,s.stone,12.5,1.8,29.6,18.9,.78,8.83)
    box(s.base,13.83,2.95,32.38,21.54,-2.85,.8)
    for x,z,a,length,n in [(12.5,11.25,SOUTH,29.6,9),(27.3,1.8,EAST,18.9,6),
                            (12.5,-7.65,NORTH,29.6,9),(-2.3,1.8,WEST,18.9,5)]:
        f=Face(s,x,z,a)
        for i in range(2):
            centres=[length*((j+.5)/n-.5) for j in range(n)]
            lo=.78+i*4.05
            f.row(s.stone,length,lo,lo+4.05,centres,1.34,2.88,lo+.30,door=n//2 if not i else -1,fine=True)
    for x,z,a,length,n in [(13.84,13.68,SOUTH,31.78,10),(29.73,2.95,EAST,21.46,7)]:
        f=Face(s,x,z,a)
        pitch=length/n
        for i in range(n+1):
            u=(i-n*.5)*pitch
            f.box(s.stone,u,2.15,-.23,.52,2.83,.52)
            for y,width in [(1,.72),(3.44,.66),(3.6,.79)]:
                f.box(s.trim,u,y,-.22,width,.15,width)
            f.box(s.stone,u,5.48,-.22,.37,1.31,.35)
            f.box(s.trim,u,7.33,-.22,.143,2.7,.143)
            f.box(s.trim,u,6.04,-.22,.43,.135,.42)
            if i==n:break
            u+=pitch/2
            def point(j,extra=0,d=.0):
                return f.p(u-(pitch-.5)*.5*math.cos(j*PI/16),3.58+(.97+extra)*math.sin(j*PI/16),d)
            for j in range(16):
                p,q=point(j),point(j+1)
                s.stone.add_quad(p,q,(q[0],4.85,q[2]),(p[0],4.85,p[2]))
                s.stone.add_quad(q,p,point(j,d=-.46),point(j+1,d=-.46))
                s.trim.add_tube(point(j,.04,.05),point(j+1,.04,.05),.063,6)
            f.box(s.trim,u,4.64,.05,.21,.33,.146)
            for y in [5.13,6.0]:f.box(s.trim,u,y,-.18,pitch,.103,.14)
            for j in range(12):
                dx=u+(j-5.5)*pitch/13
                f.box(s.trim,dx,5.55,-.18,.038,.89,.048)
                for sign in (-1,1):
                    f.rod(s.trim,(dx,5.25,-.17),(dx+.095*sign,5.59,-.17),.016,5)
            if i%3==1:f.lamp(u,4.84)
        f.box(s.stone,0,4.94,-1.52,length+.41,.36,3.48)
        f.box(s.trim,0,8.72,-1.35,length+.61,.26,3.21)
    hip(s,13.8,2.96,33.06,22.14,8.9,2.86)
    for x,z in [(1,2),(5.5,1),(10.,1),(18.,1),(24.,2),(24.,5)]:
        chimney(s,x,z,9.1,12.85,3)
    annexe(s,-10.9,5.0,17.3,12.,.55,8.4,2)
    annexe(s,-4.7,-6.48,16.2,10.85,.72,7.92,2)
    annexe(s,12.6,-9.68,15.8,4.35,.87,5.10)
    annexe(s,-27.52,1.1,6.9,20.87,-1.25,3.82,foundation=-5.2)
    annexe(s,-21.75,-14.83,14.8,6.95,.25,4.37)
    annexe(s,-18.37,.60,11.15,3.32,.45,4.10)
    for j in range(5):
        box(s.base,13.82,13.7+j*.28,4.3,.38,-.56,.78-j*.155)


def gable(s,x,z,w,depth,eaves,rise,axis=EAST,trim=True):
    """Slate planes with seam battens and scalloped projecting bargeboards."""
    f=Face(s,x,z,axis)
    h=eaves+rise
    for sign in (-1,1):
        end=Face(s,*[f.p(0,0,sign*depth/2)[i]for i in [0,2]],axis if sign==1 else axis+PI)
        s.render.add_mesh([end.p(-w/2,eaves),end.p(w/2,eaves),end.p(0,h)],[0,1,2])
        for side in (-1,1):
            n=round(w*2.2)
            def slope(t,dy=0,d=.15):
                return end.p(side*t*(w/2+.18),h-(rise+.17)*t+dy,d)
            s.green.add_tube(slope(0,.028),slope(1,.028),.072,7)
            if trim:
                for j in range(n):
                    a,b=j/n,(j+1)/n
                    for i in range(6):
                        def scallop(k):
                            u=a+(b-a)*k/6
                            return slope(u,-.16-.13*math.sin(PI*k/6),.168)
                        ring=[slope(a+(b-a)*i/6,0,.168),scallop(i),scallop(i+1),slope(a+(b-a)*(i+1)/6,0,.168)]
                        s.trim.add_quad(*(ring if side>0 else ring[::-1]))
                    s.dark.add_cylinder(*slope((a+b)/2,-.16,.196),.022,.022,.025,6)
    for sign in (-1,1):
        d=depth/2+.2
        def P(t,v):
            return f.p(sign*t*(w/2+.18),h-t*(rise+.17),v)
        corners=[P(0,d),P(1,d),P(1,-d),P(0,-d)]
        s.roof.add_quad(*(corners if sign>0 else corners[::-1]),(0,0),(w/4,0),(w/4,d),(0,d))
        for j in range(1,max(2,round(rise*6))):
            t=j/max(2,round(rise*6))
            s.roof.add_tube(P(t,-d),P(t,d),.021,4)
        s.green.add_tube(P(1,-d),P(1,d),.085,8)
    f.rod(s.roof,(0,h,-d),(0,h,d),.10,8)


def veranda(f,length,n,start=.52,soffit=3.6,depth=2.43):
    s=f.s
    pitch=length/n
    f.box(s.base,0,(start-2.53)/2,-depth*.47,length+.13,start+2.53,depth*1.17)
    f.box(s.stone,0,start-.18,-depth*.47,length+.20,.35,depth*1.22)
    f.box(s.green,0,soffit+.085,-depth/2,length+.27,.16,depth+.38)
    f.box(s.trim,0,soffit-.04,-depth/2,length+.15,.105,depth+.12)
    f.box(s.green,0,soffit+.18,.13,length+.41,.105,.19)
    for j in range(n+1):
        u=(j-n/2)*pitch
        f.box(s.trim,u,(start+soffit)/2,0,.144,soffit-start,.144)
        for h,size in [(start+.28,.23),(start+.57,.26),(soffit-.21,.18),(soffit-.06,.24)]:
            f.box(s.trim,u,h,0,size,.115,size)
        if j==n:continue
        def point(k):
            return f.p(u+.08+(pitch-.16)*k/14,soffit-.53+.435*(math.sin(PI*k/14)**.42),.06)
        for k in range(14):
            a,b=point(k),point(k+1)
            s.trim.add_quad(a,b,(b[0],soffit,b[2]),(a[0],soffit,a[2]))
            s.trim.add_tube(a,b,.045,5)
        for offset in (.25,pitch-.25):
            f.box(s.green,u+offset,soffit-.14,.095,.066,.065,.033)
        if j%2==0:f.box(s.lamp,u+pitch/2,soffit-.12,-depth/2,.13,.094,.13)


def kirribilli(s):
    # Paired east-facing gables and courtyard service wings, based on the
    # Commonwealth heritage elevations and the recesses in the surveyed plan.
    solid(s,s.render,4.52,-1.54,21.55,10.56,.52,4.74)
    for z in (-4.16,1.1):
        x=15.30
        face=Face(s,x,z,EAST)
        face.row(s.render,5.26,.52,4.74,[0],1.30,2.56,.94,door=0,fine=True,shutters=True)
        # The upper shuttered window is in the gable, forward of its backing.
        window=Face(s,x+.29,z,EAST)
        window.opening(0,4.98,1.12,1.89,shutters=True)
        gable(s,4.52,z,5.26,21.58,4.74,3.86)
    for x,z,a in [(4.52,3.74,SOUTH),(4.52,-6.82,NORTH)]:
        f=Face(s,x,z,a)
        f.row(s.render,21.56,.52,4.74,[-7.65,-2.55,2.55,7.65],1.21,2.57,.95,door=2,shutters=True,fine=True)
        for j,xx in enumerate((-5.,0,5.)):
            wide=3.4 if j==1 else 1.69
            start=4.4 if j==1 else 4.67
            px,_,pz=f.p(xx,0,-.77)
            gable(s,px,pz,wide,3.05,5.06,1.92 if j==1 else 1.32,a)
            f.box(s.render,xx,(start+5.08)/2,-.26,wide,5.08-start,2.)
            wx,_,wz=f.p(xx,0,1.025)
            Face(s,wx,wz,a).opening(0,4.55,.95,1.21,fine=False)
    veranda(Face(s,5.42,6.10,SOUTH),19.81,7)
    veranda(Face(s,17.86,-1.38,EAST),9.,5,depth=2.67)
    veranda(Face(s,9.11,-9.17,NORTH),11.80,4)
    for x,z in [(-3.,-4.6),(10.8,-4.6),(12.1,-4.6),(12.0,.84)]:
        chimney(s,x,z,5.,9.67 if x<0 else 9.82,2)
    # Three different offsets at the west end, including the projecting entry.
    for x,z,w,d,top in [(-2.42,-7.75,11.35,3.93,4.36),(-9.00,3.63,6.94,7.55,3.54),
                        (-15.63,3.21,6.21,12.38,3.94),(-7.94,9.92,7.1,5.29,3.15)]:
        lo=.74 if x>-15 else 1.62
        solid(s,s.render,x,z,w,d,lo,top)
        for k in (SOUTH,NORTH,EAST,WEST):
            aspect=k in (EAST,WEST)
            dx=-math.sin(k)*w/2;dz=math.cos(k)*d/2
            length=d if aspect else w
            kface=Face(s,x+dx,z+dz,k)
            kface.row(s.render,length,lo,top,[-length*.24,length*.24],.93,1.23,lo+.75,fine=False)
        gable(s,x,z,min(w,d),max(w,d),top,min(w,d)*.42,SOUTH if d>w else EAST,False)
    f=Face(s,7.58,-11.37,NORTH)
    solid(s,s.render,7.58,-10.16,3.78,2.44,.46,3.49)
    f.row(s.render,3.78,.46,3.5,[0],1.61,2.86,.64,arches=True,door=0,fine=True)
    gable(s,7.58,-10.16,3.78,2.44,3.49,2.16,NORTH)
    for j in (-1,1):f.lamp(j*1.29,2.48)
    for j in range(4):
        f.box(s.stone,0,.12-j*.074,.24+j*.32,2.48,.52-j*.06,.34)
        box(s.base,18.01+j*.33,1.,.36,2.73,-.46,.5-j*.155)


def hedge(s,x,z,w,y,depth=.82):
    box(s.stone,x,z,w+.15,depth,y-.94,y+.28)
    box(s.leaf,x,z,w,depth-.04,y+.24,y+1.30)
    for i in range(math.ceil(w*4)):
        a=(i+.5)/math.ceil(w*4)-.5
        s.leaf.add_cylinder(x+w*a,y+1.18,z,.40,.22,.23+.085*math.sin(i*3.5),8)


def bays(s,face,length,lo,mat,count=4):
    pts=[length*((i+.5)/count-.5) for i in range(count)]
    # The downhill elevation exposes a lower level beneath the uphill entry.
    face.row(s.stone,length,lo-3.16,lo,pts,.9,1.57,lo-2.27,fine=True)
    for k in range(3):
        y=lo+3.15*k
        face.row(s.render if k==0 else mat,length,y,y+3.15,pts,1.06,1.74,y+.74,fine=True)
    face.box(s.trim,0,lo+.095,.023,length+.024,.19,.145)
    face.box(s.trim,0,lo+3.16,.04,length+.036,.23,.23)
    face.box(s.trim,0,lo+9.33,.06,length+.19,.27,.25)


def avenue101(s):
    lo=1.61
    w=11.08
    front=-9.89
    back=10.59
    h=lo+9.45
    solid(s,s.render,0,.35,w,20.48,lo-3.16,h)
    f=Face(s,0,front,NORTH)
    f.row(s.render,w,lo-3.16,lo,[-2.91,2.91],.98,1.46,lo-2.58)
    centres=[-2.92,0.,2.92]
    for j in range(3):
        y=lo+3.15*j
        f.row(s.render,w,y,y+3.15,centres,1.26,2.12 if j<2 else 2.45,y+.39,
              arches=j==2,door=1 if j==0 else -1,fine=True)
        if not j:continue
        for u in centres:f.rail(u,y+.29,1.87,.87)
    for u in (-4.99,4.99):
        for j in range(18):
            f.box(s.trim,u,lo+.26+.51*j,.032,1.05,.485,.163)
        f.box(s.stone,u,lo+9.17,.118,1.17,.20,.36)
        f.lamp(u*.27,lo+2.13)
    for y,wid in [(lo+3.04,.27),(h,.36),(h+.29,.70)]:
        f.box(s.trim,0,y,.12,w+.33,.205,wid)
    # Stepped central parapet and shallow crown panel over the entry axis.
    for j in range(18):
        u=(j-8.5)*.37
        f.box(s.render,u,h+.5,.03,.376,.9-.55*(abs(u)/3.26)**2,.45)
    f.box(s.stone,0,h+.62,.261,2.43,.29,.09)
    for i in range(52): f.box(s.trim,(i-25.5)*.21,h-.18,.121,.11,.14,.16)
    for side in (-1,1):bays(s,Face(s,side*w/2,.35,-side*PI/2),20.48,lo,s.render,6)
    rear=Face(s,0,back,SOUTH)
    bays(s,rear,w,lo,s.render,3)
    for k in (0,1,2):
        rear.rail(0,lo+3.15*k+.34,4.65,1.01)
    # Raised volutes, return quoins and metal entrance gate.
    for side in (-1,1):
        west=Face(s,side*w/2,.35,-side*PI/2)
        for j in range(17):
            west.box(s.trim,side*9.96,lo+.26+.51*j,.047,.56,.482,.095)
        def scroll(t):
            angle=3.5*PI*t
            radius=.23*(1.-.86*t)
            return (side*(3.19+math.cos(angle)*radius),h+.68+math.sin(angle)*radius,.27)
        for j in range(28):f.rod(s.trim,scroll(j/28),scroll((j+1)/28),.038)
        for j in range(6):
            f.box(s.dark,side*(j+.5)*.14,lo+.21,2.12,.024,.97,.031)
        for dy in [-.24,.42,.65]:
            f.box(s.dark,side*.438,lo+dy,2.12,.865,.041,.048)
    # Concealed shallow roof behind the parapet.
    hip(s,0,.35,11.22,20.74,h+.08,.81)
    for j in range(38):
        x=(j-18.5)*.264
        length=9.78-abs(x)
        s.roof.add_tube((x,h+.88-abs(x)*.147,.35-length),(x,h+.88-abs(x)*.147,.35+length),.023,5)
    for u in (-3.25,3.25):
        y=lo-.06
        hedge(s,u,front-2.12,4.62,y)
        for x in [u-2.31,u+2.31]:
            f.box(s.render,x,y+.39,2.14,.3,1.13,.35)
            f.box(s.trim,x,y+.97,2.14,.37,.095,.4)
    for j in range(4):f.box(s.base,0,lo-.02-j*.10,.31+j*.35,1.74,.28,.36)


def avenue103(s):
    lo=2.69
    h=lo+9.45
    front=-11.56
    solid(s,s.brick,0,-4.61,21.70,13.90,lo-3.16,h)
    f=Face(s,0,front,NORTH)
    # Rendered lower level and five glazed upper bays under contrasting arches.
    f.row(s.render,21.70,lo-3.16,lo,[-7.,-3.,0.,3.,7.],.90,1.51,lo-2.45)
    f.row(s.stone,21.70,lo,lo+3.15,[-9.,-6.6,-4.4,-2.2,0,2.2,4.4,6.6,9.],
          1.31,2.14,lo+.46,door=4,fine=True)
    centres=[-9.17,-6.23,-3.12,0,3.12,6.23,9.17]
    for k in (1,2):
        y=lo+k*3.15
        for side in (-1,1):
            px,_,pz=f.p(side*9.08,0)
            Face(s,px,pz,NORTH).row(s.brick,3.54,y,y+3.15,[0],.81,1.36,y+.96,fine=True)
        f.row(s.brick,14.62,y,y+3.15,centres[1:-1],1.34,2.48 if k==2 else 2.12,y+.28,
              arches=k==2,fine=True)
        for i,u in enumerate(centres[1:-1]):
            if k==2:
                f.rail(u,y+.23,1.81,.78,curved=i%2==0)
                for j in range(25):
                    a,b=(j+.03)*PI/25,(j+.965)*PI/25
                    cy=y+2.09
                    def pt(t,r):return f.p(u+math.cos(t)*r,cy+math.sin(t)*r,.083)
                    s.brick.add_quad(pt(a,.99),pt(b,.99),pt(b,.781),pt(a,.781))
                    s.dark.add_tube(pt(a,.973),pt(a,.80),.01,4)
            elif i in (1,2,3):
                f.rail(u,y+.18,1.9,.59)
            for sign in (-1,1):f.rod(s.trim,(u,y+2.39,-.15),(u+sign*.57,y+2.04,-.15),.026,5)
    for u in (-4.66,4.66):
        f.box(s.brick,u,lo+6.25,.124,.35,6.36,.24)
        f.box(s.stone,u,lo+3.19,.124,.42,.21,.32)
    f.box(s.stone,0,lo+2.94,.55,4.13,.23,1.42)
    f.box(s.render,0,lo+2.68,.41,3.87,.25,.57)
    f.box(s.dark,0,lo+2.66,.713,2.92,.15,.05)
    for u in (-1.18,1.18):f.lamp(u,lo+2.06)
    # Fine horizontal brick courses and alternating joints on the exposed piers.
    for j in range(66):
        y=lo+3.18+j*.093
        for i,u in enumerate((-10.32,-7.67,-4.67,-1.56,1.56,4.67,7.67,10.32)):
            wid=.92 if abs(u)>10 else 1.28
            def line(x0,x1,y0,y1):
                s.stone.add_quad(f.p(x0,y0,.009),f.p(x1,y0,.009),f.p(x1,y1,.009),f.p(x0,y1,.009))
            line(u-wid/2,u+wid/2,y,y+.008)
            for col in range(3):
                x=u+(col-1)*.33+(j%2)*.14
                line(x,x+.009,y+.008,y+.093)
    for k in range(30):
        f.box(s.trim,(k-14.5)*.73,h-.16,.49,.091,.28,.99)
    for sign in (-1,1):
        x=sign*6.35
        solid(s,s.brick,x,7.34,9.,10.57,lo-3.16,h)
        bays(s,Face(s,x,12.625,SOUTH),9,lo,s.brick,3)
        bays(s,Face(s,x-sign*4.5,7.34,sign*PI/2),10.57,lo,s.brick,3)
        bays(s,Face(s,sign*10.85,.53,-sign*PI/2),24.19,lo,s.brick,7)
        hip(s,x,7.35,9.29,11.14,h,.98,s.tile)
        for j in range(10):
            # Ridge caps follow the two lower tiled wings.
            r=(j+1)/11
            for side in (-1,1):
                s.tile.add_tube((x-4.64*r,h+.98*(1-r),7.35+side*(.925+4.64*r)),
                                (x+4.64*r,h+.98*(1-r),7.35+side*(.925+4.64*r)),.031,6)
    bays(s,Face(s,0,2.34,SOUTH),3.71,lo,s.brick,1)
    hip(s,0,-4.61,22.06,15.63,h,1.91,s.tile)
    for j in range(18):
        t=(j+1)/19
        for side in (-1,1):
            r=3.215+7.815*t
            z=-4.61+side*7.815*t
            s.tile.add_tube((-r,h+1.91*(1-t),z),(r,h+1.91*(1-t),z),.037,6)
    for x in (-6.34,6.34):
        f.box(s.stone,x,lo-.27,2.42,9.02,1.46,.26)
        for j in range(4):
            f.box(s.render,x+(j-1.5)*2.92,lo+.035,2.42,.33,1.75,.39)
        hedge(s,x,front-1.71,8.78,lo-.31)


HOUSE_PLAN='https://www.legislation.gov.au/F2025L01098/asmade/2025-09-18/text/original/epub/OEBPS/document_1/'
HISTORY='https://www.northsydney.nsw.gov.au/directory-record/1551/kirribilli-history-walk'
GG='https://www.gg.gov.au/about-governor-generalgovernor-generals-official-residences/admiralty-house'
COMMONS='https://commons.wikimedia.org/wiki/File:'
AUTH='TheWorld contributors (Codex)'
MODELS=[
    ('admiralty-house',admiralty,120288382,24.,'海军部大厦','Admiralty House',
     'The sandstone arcades turn onto the harbour end below a lighter upper gallery and hipped roof.',
     '砂岩拱廊沿两面立面展开，二层围以轻巧的栏杆，灰坡屋顶上排列着浅色烟囱。',
     'Sandstone masonry and timber upper gallery with hipped roofs.',GG,(6.,19.,70.)),
    ('kirribilli-house',kirribilli,120288552,5.9,'基里比利府','Kirribilli House',
     'Two east gables terminate twin roof ridges above a timber veranda. Three smaller gables punctuate the south slope.',
     '东侧双山墙带有浅色花边和绿色百叶。南面长廊上方有三处小山墙。',
     'Rendered masonry, slate gable roofs and timber veranda.',HOUSE_PLAN+'document_1.html',(59.,14.,44.)),
    ('kirribilli-avenue-101',avenue101,555403729,15.3,'基里比利大道101号','101 Kirribilli Avenue',
     'Three round-headed French windows face the avenue above six square iron balconies and a clipped hedge.',
     '白色墙面上有三扇拱窗和上下两排方形铁艺阳台，墙角分层，上方是浅弧形女儿墙。',
     'Painted masonry apartment building with projecting bracketed balconies.',HISTORY,(-175.,12.,29.)),
    ('kirribilli-avenue-103',avenue103,555403727,15.3,'基里比利大道103号','103 Kirribilli Avenue',
     'Arched brickwork and curved metal balconies rise above the cream entry. The rear wings enclose a narrow court.',
     '红砖拱券下交替排列弧形与方形阳台，浅色入口沿街展开，两翼在后方围出狭长天井。',
     'Exposed brick upper walls, rendered lower storey, projecting eaves and tiled roof.',HISTORY,(149.,12.,34.))
]


def photo(url,author,view,obs,date='Undated',rights='Reference only. All rights retained by the source.',image=None):
    entry=dict(url=url,author=author,license=rights,date=date,cameraView=view,cameraHeightAGLM=None,
               altitudeEvidence='No measured camera height above local ground was available.',observation=obs)
    if image:entry['imageUrl']=image
    return entry


def references():
    public='Public exterior from the harbour'
    docs=HOUSE_PLAN+'document_1.html'
    return {
      120288382:[
        photo(COMMONS+'Admiralty_House_Sydney_2007.jpg','Cricketgirl',public,
              'A sloping landscaped terrace and retaining walls rise from the shore. A grey hip roof covers the lower arcade and upper gallery.',
              '2007-01 to 2007-03','CC BY-SA 3.0'),
        photo(COMMONS+'Admiralty_House,_Kirribilli_(8823530532).jpg','arjunalistened',public,
              'A central flight of steps interrupts the long garden front below white capped chimneys.',
              '2011-12-03','CC BY-SA 2.0'),
        photo(COMMONS+'Admiralty_House,_Kirribilli_(4625663434).jpg','Photographic Collection from Australia',
              'Historic garden elevation','Shallow arches, keystones, square pier bases and fine upper metal railings are visible in the archival view.',
              '2008-12-12 archival file metadata. Original capture date unknown.','CC BY 2.0')],
      120288552:[
        photo(COMMONS+'Kirribilli_House_(2019).jpg','Anton Leddin','Ground-level oblique',
              'Scalloped pale bargeboards edge the twin gables. Green shutters flank upper windows. The porch has shaped timber corner brackets.',
              '2019-05-04','CC BY-SA 4.0'),
        *[photo(docs,'AECOM, Kirribilli House heritage management plan',direction,obs,'2023',image=HOUSE_PLAN+file)
          for file,direction,obs in [
              ('image.028.jpeg','East facade, figure 3-18','Two steep gables stand above a six-column veranda. The roof ridges run east to west.'),
              ('image.029.jpeg','South facade, figure 3-19','Eight posts support the long porch. A larger gable sits between two narrow dormers.'),
              ('image.031.jpeg','West elevation, figure 3-21','Smaller service ranges and the projecting gabled entry screen the end of the main ridge.'),
              ('image.033.jpeg','Veranda detail, figure 3-23','Scalloped timber framing, narrow posts and green shutters surround the shaded veranda.')]]],
      555403729:[
        photo('https://raywhitelowernorthshore.com.au/properties/sold-residential/nsw/kirribilli-2061/apartment/2970525',
              'Ray White Lower North Shore Group, photographer uncredited','Street corner exterior',
              'A white three-bay elevation has rectangular metal balconies, three round-headed top windows, relief at both corners and a projecting cornice. The return drops toward the harbour.',
              image='https://cdn6.ep.dynamics.net/s3/rw-propertyimages/e38e-H2970525-72492587__1695775795-19277-Kirribilli12101KirribilliFacadeb.jpg?format=jpeg&maxwidth=1280'),
        photo('https://www.realestate.com.au/sold/property-apartment-nsw-kirribilli-148221460',
              'Published on realestate.com.au, photographer uncredited','Street elevation',
              'The stepped central parapet has two scrolled end details. The two hedges flank a narrow metal gate. Balcony brackets project below the six platforms.',
              image='https://i2.au.reastatic.net/800x600/c751549e0714fd41019bf77a20d8895fa8f2b7179d1f0bfba7d54685ef53ba06/image.jpg')],
      555403727:[
        photo('https://www.century21.com.au/property/residential/buy/nsw/2061/kirribilli/172679',
              'Century 21, photographer uncredited','Avenue exterior',
              'Upper red brickwork has alternating curved and rectangular railings. The entrance canopy projects below the central balcony.',
              image='https://www.century21.com.au/photos/1082/172679_992128big.jpg'),
        photo('https://theagency.com.au/property/24-103-kirribilli-avenue-kirribilli-nsw-2061-18223/',
              'The Agency, photographer uncredited','Street corner exterior',
              'Radiating brick voussoirs surround arched white fanlights. A deep roof overhang exposes pale rafters. A low masonry wall borders the garden.',
              image='https://storage.malcolm.theagencymiddleware.io/images/66267/listing_image/3Kuns2JQRoFZmvqlLN79XXserPACc9RI8SXafyQr.jpg')]
    }


def route(ground,name,a,b,alt=None,pitch=0):
    delta=math.radians(b[0]-a[0])*math.cos(math.radians(a[1]))
    direction=math.degrees(math.atan2(delta,math.radians(b[1]-a[1])))%360
    def height(p):return round(ground.sample(*p)+.36,3) if alt is None else alt
    return dict(name=name,lon=a[0],lat=a[1],altM=height(a),endLon=b[0],endLat=b[1],
                endAltM=height(b),headingDeg=round(direction,2),pitchDeg=pitch)


def configure(inventory,raster,g):
    west,south,east,north=inventory['bounds']
    departure=(151.217343,-33.8506428)
    shore=(151.220278,-33.85054)
    water=route(g,'基里比利角东岸航道',shore,(151.220389,-33.850905),.03)
    return dict(schemaVersion='theworld.region/v1',id=str(ROOT),adcode='15950',
        name='悉尼 · 基里比利角',nameEn='Sydney · Kirribilli Point',
        description='沿悉尼港北岸的砂岩坡地，从海军部大厦与基里比利府的花园走向基里比利大道上的两座战间期公寓。',
        origin=dict(lon=round((west+east)/2,7),lat=round((south+north)/2,7),altM=0.),
        coordinateSystem=raster['coordinateSystem'],bounds=inventory['bounds'],waterLevelM=.03,
        minimumBuildingAreaM2=.1,lighting=dict(glassGain=.12,facadeGain=.53,roadGain=.22),
        maxShipOffsetM=2.,spawnPoints=dict(
            overview=dict(name='基里比利角滨水全景',lon=151.21927,lat=-33.8531,altM=139.,
                          headingDeg=335,pitchDeg=-33,distanceM=225.),
            drone=route(g,'悉尼港北岸低空航段',(151.217016,-33.85235),(151.219877,-33.852038),62,-22),
            drive=route(g,'基里比利大道街景',departure,(151.218106,-33.850903)),
            walk=route(g,'比尤拉街滨海坡道',(151.217321,-33.850709),(151.217156,-33.85119)),
            cruise=water,rafting=water),
        attribution=[*inventory['sources'],*raster['sourceCredits'],
            dict(name=AUTH,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/',
                 notes='Original architectural geometry. Reference photographs are cited in the dossiers and are not distributed.')])


def run(*args):
    subprocess.run([str(a)for a in args], check=True)


def garden(s,oid,enu,g,angle):
    """Harbour-side tree groups flanking the documented garden fronts."""
    sites={120288382:[(-22,19,7.8),(-16,20,6.8),(31,17,8.9),(35,6,6.8),(23,26,4.35),(-29,-16,6.7)],
           120288552:[(-15,11,6.1),(-1,11,4.1),(19,-11,6.4),(21,8,3.3),(-18,-8,5.3)]}
    radians=math.radians(angle)
    for i,(x,z,h) in enumerate(sites.get(oid,[])):
        lon=enu.lon0+(x*math.cos(radians)-z*math.sin(radians))/enu.m_per_lon
        lat=enu.lat0-(x*math.sin(radians)+z*math.cos(radians))/enu.m_per_lat
        y=g.sample(lon,lat)-g.sample(enu.lon0,enu.lat0)
        s.brick.add_cylinder(x,y-.7,z,h*.028,h*.017,h*.62+.7,7)
        for k in range(8):
            a=k*2.4+i
            r=h*(.23 if k<5 else .113)
            dx,dz=math.cos(a)*r,math.sin(a)*r
            reach=y+h*(.62+.034*k)
            s.brick.add_tube((x,y+h*(.29+.029*k),z),(x+dx,reach,z+dz),h*.014,5)
            s.leaf.add_sphere(x+dx,reach,z+dz,h*.222,h*.177,h*.216,4,7)
            s.leaf.add_sphere(x+dx*.4,reach+h*.06,z+dz*.42,h*.212,h*.168,h*.203,4,7)


def prepare(build_all):
    inventory=read(RAW/'osm/inventory.json')
    raster=read(RAW.parent/'planning/raster-summary.json')
    ground=RasterGrid(read(RAW/'raster/ground.json'))
    cfg=configure(inventory,raster,ground)
    save(RAW/'region-config.json',cfg)
    if not (ROOT/'manifest.json').exists():save(ROOT/'manifest.json',cfg)
    with zipfile.ZipFile(SRC) as z:
        fs=json.loads(z.read('kirribilli-point/building.geojson'))['features']
    all_features={f['properties']['osm_id']:f for f in fs}
    photos=references()
    registry=[]
    reviewed=dict(photos={},landmarkViews={})
    for key,model,oid,angle,cn,en,desc,zh,construction,url,camera in MODELS:
        f=all_features[oid]
        p=f['properties']
        lon,lat=p['centroidLon'],p['centroidLat']
        anchor=round(ground.sample(lon,lat),3)
        enu=LocalENU(lon,lat)
        radius=math.ceil(max(math.hypot(*enu.to_xz(*xy[:2])) for xy in f['geometry']['coordinates'][0]))+3
        s=House()
        model(s)
        garden(s,oid,enu,ground,angle)
        stats,height=s.finish(key,angle)
        assert 25000<=stats['triangles']<=160000 and stats['bytes']<=8_000_000 and stats['primitives']<=16
        registry.append(dict(id=key,name=cn,nameEn=en,category='civic' if oid<500000000 else 'residential',
                       file=f'landmarks/{key}.glb',lon=lon,lat=lat,baseAltM=anchor,
                       yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=[oid],
                       countsTowardBuildingCoverage=True,heightM=height,extentRadiusM=radius,
                       focusYawDeg=camera[0],focusPitchDeg=camera[1],focusDistanceM=camera[2],
                       focusAltM=round(anchor+height*.48,3),description=zh,descriptionEn=desc,
                       author=AUTH,generator=GEN,license='CC-BY-4.0'))
        names=[]
        for i,v in enumerate(photos[oid]):
            if v['url'].startswith(COMMONS):
                name=key+'-'+str(i)
                reviewed['photos'][name]=v
                names.append(name)
        reviewed['landmarkViews'][key]=names
        profile=dict(officialName=en,architecturalHeightM=height,floors=int(p['building:levels']),
             structuralSystem=construction,
             keyFeaturesVerified=[zh,desc],
             modelAssumptions=[
                 'Height is an estimate from the mapped storeys, footprint and visible proportions. The model height includes the tallest chimney or parapet. No rooftop survey was available.',
                 f'The main axis is rotated {angle:g} degrees clockwise from east. The exterior follows the mapped wings. Fine spacing, courtyard surfaces and concealed roof pitches are approximate.',
                 'The local centroid samples the 5 m bare-earth grid. Tree positions and crowns are visual approximations of garden photographs. The foundation follows the overall slope. Elevations use the approximate AHD71 datum.'],
             referenceSources=['https://www.openstreetmap.org/way/'+str(oid),url]+
                ([HOUSE_PLAN+'image.175.jpeg',HOUSE_PLAN+'image.176.jpeg',HOUSE_PLAN+'image.177.jpeg']if oid==120288552 else []),
             photoReferences=photos[oid],
             nightLighting=dict(signature='Warm window sills and entrance lights are an artistic estimate. No verified night exposure established the exact luminaires or their colours.',
                   supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],
                   emissiveMaterials=['mat_led_accent_secondary','mat_window_warm']))
        if oid==120288552:
            profile['modelAssumptions'].append('East, south and west orientations follow Design 5 elevation drawings reproduced as figures 5-62 through 5-64 in the 2025 management plan.')
        if oid>=500000000:
            profile['modelAssumptions'].append('The ground drops to the south. A partly exposed lower wall is visible below the three street storeys. The hidden rear openings and roof slopes are inferred.')
        target=ROOT/f'building/{key}.json'
        dossier=read(target) if target.exists() else {}
        dossier['architecturalAudit']=profile
        save(target,dossier)
    save(ROOT/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=str(ROOT),
         landmarks=registry,attribution=[cfg['attribution'][0],cfg['attribution'][-1]]))
    save(REF/'footprint-inventory.json',inventory)
    save(REF/'reviewed.json',reviewed)
    save(REF/'elevation-reference.json',dict(source=raster['sourceCredits'][0],
        method=raster['method'],waterReference=raster['waterReference'],region=raster['regions']['kirribilli-point']))
    run(sys.executable,'pipeline/scout_building_references.py','--region-dir',ROOT,'--osm-zip',SRC)
    scout=read(REF/'scouted-references.json')
    for lm in scout['landmarks']:
        oid=next(e['replacesOsmIds'][0]for e in registry if e['id']==lm['id'])
        lm['additionalPhotoReferences']=[v for v in photos[oid] if not v['url'].startswith(COMMONS)]
    save(REF/'scouted-references.json',scout)
    style=read(REF/'style-overrides.json')
    overrides=style['overrides']
    for v in inventory['candidates']:
        n=v['uid'].split('/')[1]
        t=v['tags']
        kind=t.get('building')
        levels=int(t.get('building:levels',0))
        if kind in ('garage','service','shed') or (not levels and v['approximateAreaM2']<50):
            style_name,material_id='industrial_depot','mat_facade_industrial_metal'
        elif kind=='apartments' or levels>=4:
            style_name='residential_balcony_tower'
            material_id='mat_facade_residential_modern' if levels>=6 else 'mat_facade_residential_balcony'
        elif levels<=2:
            style_name,material_id='academic_campus','mat_facade_brick_academic'
        else:
            style_name,material_id='residential_balcony_tower','mat_facade_residential_warm'
        overrides.setdefault(n,dict(osmId=n,name=t.get('name',''))).update(archetype=style_name,
           facadeMaterial=material_id,reference='Kirribilli Avenue street exterior and OSM use and floor tags')
        if not levels and not t.get('height'):
            # A 9 m² outbuilding formerly inherited the generic tower profile.
            # Keep its footprint and mark the inferred eaves as an estimate.
            if kind in ('garage','service','shed') or v['approximateAreaM2']<100:
                low=2.75
            else:
                low=4.15
            overrides[n].update(heightM=low, heightSource='Estimated single-storey ancillary structure from use, plan area and the low shoreline wings visible in the Admiralty House harbour photos. No surveyed roof elevation.')
        if int(n) in photos:
            overrides[n].update(heightM=next(e['heightM'] for e in registry if e['replacesOsmIds']==[int(n)]),
                                heightSource='Photographic proportion estimate from the individual building dossier.')
    style['summary']=dict(totalOverrides=len(overrides),byArchetype=dict(Counter(v['archetype']for v in overrides.values())))
    save(REF/'style-overrides.json',style)
    if build_all:
        run(sys.executable,'pipeline/build_region.py','--region-dir',ROOT,'--osm-zip',SRC,'--dem-json',RAW/'raster/dem.json',
            '--ground-json',RAW/'raster/ground.json','--landcover-json',RAW/'raster/landcover.json',
            '--config-json',RAW/'region-config.json')
        # The district samples its original citywide 5 m grid. Report only
        # the cells in this block in the regional elevation metadata.
        manifest=read(ROOT/'manifest.json')
        actual=raster['regions']['kirribilli-point']['elevation']
        manifest['stats']['elevationRangeM']=[actual['minM'],actual['maxM']]
        save(ROOT/'manifest.json',manifest)
        run(sys.executable,'pipeline/sync_building_provenance.py','--region-dir',ROOT)
        run(sys.executable,'pipeline/export_engine_package.py','--region-dir',ROOT)
        run('node','pipeline/validate_region.mjs',ROOT)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true',help='Build the region and run the scoped audit and export.')
    prepare(parser.parse_args().all)
