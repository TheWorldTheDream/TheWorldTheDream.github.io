#!/usr/bin/env python3
"""Geometric recreations of the three Huaxi LIVE sports venues, ENU metres.

Publicly displayed project photography (Urbantect, Instinct Fabrication and
the Banan government) informs geometry only. No photographs are embedded.
"""
import math
from pathlib import Path

import numpy as np
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUT = REPO_ROOT / "asia/china/chongqing/chongqing/banan/landmarks"


def materials():
    return {
        "concrete": MeshBuilder("mat_concrete_architectural", base_color=(.53,.54,.55,1)),
        "dark": MeshBuilder("mat_metal_anodized_silver", base_color=(.18,.23,.28,1)),
        "metal": MeshBuilder("mat_metal_anodized_silver", base_color=(.83,.86,.89,1)),
        "glass": MeshBuilder("mat_glass_clear_structural", base_color=(.43,.52,.60,1)),
        "roof": MeshBuilder("mat_concrete_architectural", base_color=(.19,.22,.25,1)),
        "pave": MeshBuilder("mat_stone_granite_plaza", base_color=(.67,.69,.71,1)),
        "colors": MeshBuilder("mat_metal_anodized_silver", use_vertex_color=True),
        "surface": MeshBuilder("sports_surface", metallic=0, roughness=.85, use_vertex_color=True),
        "led": MeshBuilder("mat_led_accent_secondary", base_color=(.45,1,.79,1), emissive=(.20,.8,.43)),
        "led2": MeshBuilder("mat_led_accent_primary", base_color=(1,.35,.60,1), emissive=(1,.21,.43)),
        "white": MeshBuilder("mat_led_accent_secondary", base_color=(1,.94,.80,1), emissive=(.87,.82,.70)),
    }


def rounded(hx, hz, rx, rz, y, offset=(0,0), samples=32):
    """Rounded rectangle with consistent sampling on each corner and side."""
    pts = []
    # Each quadrant contains a corner followed by the adjoining straight side.
    centers = [(hx-rx,hz-rz),(-hx+rx,hz-rz),(-hx+rx,-hz+rz),(hx-rx,-hz+rz)]
    for k,(cx,cz) in enumerate(centers):
        a = k*math.pi/2
        for t in np.linspace(a,a+math.pi/2,samples,endpoint=False):
            pts.append((offset[0]+cx+rx*math.cos(t), y, offset[1]+cz+rz*math.sin(t)))
        end = np.array((cx+rx*math.cos(a+math.pi/2),cz+rz*math.sin(a+math.pi/2)))
        nx,nz=centers[(k+1)%4]
        nxt=np.array((nx+rx*math.cos(a+math.pi/2),nz+rz*math.sin(a+math.pi/2)))
        if np.linalg.norm(nxt-end)>1e-6:
            for t in np.linspace(0,1,samples//2,endpoint=False):
                q=end+(nxt-end)*t
                pts.append((q[0]+offset[0],y,q[1]+offset[1]))
    return np.array(pts)


def capsule(radius, straight, y):
    """Closed oval stadium section, long axis north/south."""
    pts=[]
    for a in np.linspace(0,math.pi,48,endpoint=False):
        pts.append((radius*math.cos(a)-2.5,y,straight+radius*math.sin(a)-2.5))
    for z in np.linspace(straight,-straight,32,endpoint=False):
        pts.append((-radius-2.5,y,z-2.5))
    for a in np.linspace(math.pi,2*math.pi,48,endpoint=False):
        pts.append((radius*math.cos(a)-2.5,y,-straight+radius*math.sin(a)-2.5))
    for z in np.linspace(-straight,straight,32,endpoint=False):
        pts.append((radius-2.5,y,z-2.5))
    return np.array(pts)


def strip(mat, low, high, inward=False, valid=None, color=None):
    """Connect rings; low/high can also describe outer/inner top surfaces."""
    for i in range(len(low)):
        if valid is not None and not valid(i):
            continue
        j = (i+1) % len(low)
        a,b,c,d=low[i],high[i],high[j],low[j]
        if np.linalg.norm(a-d)<1e-7 or np.linalg.norm(b-c)<1e-7:
            continue
        scale=max(.10, np.linalg.norm(d-a)/4)
        rise=max(.10,np.linalg.norm(b-a)/4)
        uv=((0,0),(0,rise),(scale,rise),(scale,0))
        if inward:
            mat.add_quad(d,c,b,a,*uv,color=color)
        else:
            mat.add_quad(a,b,c,d,*uv,color=color)


def cap(mat, ring, center=None, color=None):
    """Triangulate a convex roof upward, with metric UVs."""
    center=np.mean(ring,axis=0) if center is None else np.array(center)
    pts=np.vstack([center,ring])
    ids=[]
    for i in range(len(ring)):
        ids.extend([0,1+(i+1)%len(ring),i+1])
    mat.add_mesh(pts,np.array(ids),uv=pts[:,[0,2]]/5,col=color)


def beam(mat,a,b,width=.16,depth=.20,color=None):
    """Rectangular horizontal member or slanted panel brace."""
    a,b=np.array(a),np.array(b)
    mat.add_tube(a,b,width/2,segments=4,color=color)


def columns(mat,ring,h,spacing=3):
    for i,p in enumerate(ring):
        if i%spacing==0:
            mat.add_box(p[0],p[1]+h/2,p[2],.48,h,.48,cap_bottom=True)


def arena():
    m=materials()
    r=lambda hx,hz,rx,rz,y,o=(0,0):rounded(hx,hz,rx,rz,y,o)
    # Distinct lower rounded plaza and elevated circulation terrace,
    # aligned with the OSM relation; the roof is offset to the east.
    podium=lambda y:r(92.5,87.5,18,18,y,(5,2))
    strip(m["concrete"],podium(-2.8),podium(.25))
    cap(m["pave"],podium(.25))
    for y in (4.6,9.25):
        low=r(88,83,20,20,y-4.35,(5,2))
        hi=r(88,83,20,20,y-.42,(5,2))
        strip(m["glass"],low,hi)
        columns(m["dark"],low,3.93,3)
        strip(m["metal"],r(88.5,83.5,20,20,y-.42,(5,2)),r(88.5,83.5,20,20,y,(5,2)))
    strip(m["concrete"],podium(9.15),podium(9.65))
    cap(m["pave"],podium(9.65))
    # Main glazed drum and rippling outer perforated aluminum envelope.
    o=(14.9,6.2)
    shell=lambda hx,hz,y:r(hx,hz,41,42,y,o)
    bottom=shell(61.5,51.5,9.7)
    top=shell(61,50,32.85)
    strip(m["glass"],bottom,top)
    for a,b in zip(bottom[::2], top[::2]):
        m["dark"].add_tube(a,b,.07,segments=4)
    levels=[(9.7,64,54),(14.0,66,56),(19.2,63.5,54.5),(24.9,66.0,56.4),(29.2,64.7,55.8),(33.0,65.5,56.5)]
    rings=[]
    for k,(y,x,z) in enumerate(levels):
        q=shell(x,z,y)
        q[:,1]+=np.sin(np.arange(len(q))*2*math.pi/len(q)*2+.6)*(.8 if k not in (0,5) else 0.0)
        rings.append(q)
    # Individual real panel-like slats, tilted toward their upper edge.
    # Small intervals between slats expose the recessed glazed wall.
    for k,(a,b) in enumerate(zip(rings[:-1],rings[1:])):
        for i in range(len(a)):
            j=(i+1)%len(a)
            a0=a[i]*.96+a[j]*.04
            a1=a[i]*.04+a[j]*.96
            b0=b[i]*.82+b[j]*.18
            b1=b[i]*.02+b[j]*.98
            for t in range(4):
                u0=t/4+.025; u1=(t+1)/4-.02
                p0=a0+(b0-a0)*u0;p1=a1+(b1-a1)*u0
                p2=a1+(b1-a1)*u1;p3=a0+(b0-a0)*u1
                m["metal"].add_quad(p0,p3,p2,p1)
        if k in (0,2,4):
            led=a.copy(); hi=a.copy();hi[:,1]+=.16
            led[:,[0,2]]=(led[:,[0,2]]-np.array(o))*1.005+np.array(o)
            hi[:,[0,2]]=led[:,[0,2]]
            strip(m["led2"],led,hi)
    # Dark roof beautifully visible in the as-built aerial image.
    a=shell(65.5,56.5,33)
    b=shell(63.5,54.8,34.1)
    strip(m["dark"],a,b)
    cap(m["roof"],b)
    # Exterior LED screen, black casing and separately modeled luminous fascia.
    for s in (-1,1):
        m["dark"].add_box(14.9,22.7,6.2+s*55.8,18.2,8.1,.75)
        m["white"].add_box(14.9,22.7,6.2+s*56.25,16.8,6.75,.15)
    # Lower tier entry stairs, railings, glass doors, and perimeter fixtures.
    for x in (-38,5,48):
        for i in range(12):
            m["pave"].add_box(x,.15+i*.22,90-i*.42,13,.30,1.0)
        for side in (-1,1):
            beam(m["metal"],(x+side*6.3,.8,91),(x+side*6.3,3.5,84.5),.08)
    for p in podium(9.75)[::5]:
        m["metal"].add_box(p[0],10.1,p[2],.09,.9,.09)
    strip(m["led"],podium(4.4),podium(4.57))
    write_glb(OUT/"huaxi-main-arena.glb",list(m.values()),"Bloomage LIVE Yudong Arena")


def stadium():
    m=materials()
    C=lambda r,y:capsule(r,40,y)
    # Open bowl. Plinth occupies the rim only, while the running track and
    # marked field remain at the original interior ground level.
    strip(m["concrete"],C(85,-2.8),C(85,2.1))
    strip(m["glass"],C(82,.4),C(82,7.2))
    columns(m["dark"],C(82,.4),6.8,2)
    strip(m["pave"],C(83,7.1),C(72,7.1))
    # Green artificial-turf field and brick-red eight-lane track.
    cap(m["surface"],C(36.5,.35),color=(.12,.43,.19))
    strip(m["surface"],C(46.4,.37),C(36.5,.37),color=(.54,.20,.15))
    strip(m["pave"],C(48.2,.33),C(46.4,.33))
    for i in range(9):
        r=36.5+i*1.22
        strip(m["surface"],C(r+.035,.39),C(r-.035,.39),color=(.93,.91,.83))
    # Football lines and goal frames, viewed from elevated cameras.
    fieldz=52.5
    for x in (-34,34):
        m["surface"].add_box(x,.4,-2.5,.18,.07,105,color=(.94,.94,.91))
    for z in (-fieldz,0,fieldz):
        m["surface"].add_box(0,.4,z-2.5,68,.07,.18,color=(.94,.94,.91))
    for angle in np.linspace(0,2*math.pi,64,endpoint=False):
        angle2=angle+2*math.pi/64
        a=(9.15*math.cos(angle),.42,9.15*math.sin(angle)-2.5)
        b=(9.15*math.cos(angle2),.42,9.15*math.sin(angle2)-2.5)
        beam(m["surface"],a,b,.17,color=(.94,.94,.91))
    for s in (-1,1):
        z=s*fieldz-2.5
        for x in (-3.66,3.66):
            beam(m["metal"],(x,.4,z),(x,2.85,z),.13)
        beam(m["metal"],(-3.66,2.85,z),(3.66,2.85,z),.13)
        for x in (-20.15,20.15):
            m["surface"].add_box(x,.42,z-s*8.25,.18,.07,16.5,color=(.94,.94,.91))
        m["surface"].add_box(0,.42,z-s*16.5,40.3,.07,.18,color=(.94,.94,.91))
    # Distinct terraced seating risers with colored sectors, as seen in the
    # landscape photographer's overhead reference. 22 sector divisions.
    colors=[(.22,.57,.67),(.86,.56,.08),(.65,.25,.24),(.44,.51,.58),(.22,.54,.48),(.82,.51,.07)]
    for row in range(29):
        radius=48.1+row*1.20
        y=1.0+row*.54
        outer=C(radius+1.20,y+.54);inner=C(radius,y+.54)
        low=C(radius,y)
        strip(m["concrete"],low,inner,inward=True)
        for i in range(len(inner)):
            sector=i*22//len(inner); j=(i+1)%len(inner)
            c=colors[sector%len(colors)]
            if (i*22)%len(inner)<22:
                c=(.65,.65,.64)
            strip(m["surface"],outer,inner,valid=lambda k:k==i,color=c)
        # Narrow concrete rail at every four rows.
        if row%5==4:
            strip(m["metal"],C(radius+.13,y+.58),C(radius+.13,y+.67),inward=True)
    strip(m["pave"],C(84,17.0),C(82.9,17.0))
    # Renovated east and southeast perforated aluminum skin rises as a sail.
    low=C(84.8,7.5); hi=C(85.25,18.5)
    for i,p in enumerate(hi):
        if p[0]<-3:
            p[1]=15.6+max(0,1+p[0]/85)*1.4
    strip(m["metal"],low,hi,valid=lambda i:low[i][0]<-6 and low[i][2]<10)
    for i in range(len(low)):
        j=(i+1)%len(low)
        if low[i][0]<-6 and low[i][2]<10:
            continue
        for k in range(9):
            f0=k/9+.014;f1=(k+1)/9-.014
            a=low[i]+(hi[i]-low[i])*f0
            b=low[j]+(hi[j]-low[j])*f0
            c=low[j]+(hi[j]-low[j])*f1
            d=low[i]+(hi[i]-low[i])*f1
            m["metal"].add_quad(a,d,c,b)
        beam(m["dark"],low[i],hi[j],.12)
    hi2=hi.copy();hi2[:,1]+=.23
    strip(m["metal"],hi,hi2)
    lower=C(85.4,7.1);upper=C(85.4,7.24)
    strip(m["led"],lower,upper)
    # Angular glass-fronted commercial boxes below elevated circulation.
    for i in range(0,len(low),8):
        x,_,z=low[i]
        if x<0 and z<5: continue
        j=(i+1)%len(low)
        t=low[j]-low[i];yaw=math.atan2(t[2],t[0])
        c=colors[(i//8)%len(colors)]
        m["colors"].add_box(x,3.9,z,9.2,4.6,4.2,yaw=yaw,color=c)
        m["glass"].add_box(x+math.cos(yaw+math.pi/2)*2.2,4,z+math.sin(yaw+math.pi/2)*2.2,8.1,3.5,.22,yaw=yaw)
    # Four floodlight masts. Aerial photos show arrays at both ends.
    for x in (-56,51):
        for z in (-92,87):
            m["dark"].add_cylinder(x,14,z,.42,.20,17.3,segments=10)
            m["metal"].add_box(x,31.3,z,6.4,.45,1.1)
            for k in range(7):
                m["white"].add_box(x+(k-3)*.85,31.3,z+(.55 if z<0 else -.55),.65,.65,.2)
    write_glb(OUT/"banan-stadium.glb",list(m.values()),"Banan HI-ZONE Stadium")


def hall():
    m=materials()
    # Reused old gym with flat dark roof and continuous curved rib panel
    # section above the open colonnade. OSM rectangle 99 x 76.5m.
    m["concrete"].add_box(0,-1.28,0,97,3.04,75,cap_bottom=True)
    m["pave"].add_box(0,.25,0,99,.20,76.5)
    m["glass"].add_box(0,3.8,0,87,6.8,64.8)
    for s in (-1,1):
        for x in np.linspace(-42,42,13):
            m["concrete"].add_cylinder(float(x),.4,s*33.4,.57,.57,6.2,12)
        for z in np.linspace(-29.5,29.5,10):
            m["metal"].add_box(s*43.6,3.7,float(z),.18,6.6,.15)
        for x in np.linspace(-42,42,30):
            m["metal"].add_box(float(x),3.7,s*32.5,.15,6.6,.18)
    # Roof is planar with shallow edge cove; curved side sections follow
    # the reference photo's dark-and-silver vertical folded aluminum ribs.
    profile=[(6.3,41.5,31.8),(7.2,45,34.8),(8.9,47.7,37),(11.0,49.2,38.25),(15.1,49.2,38.25),(19.0,48.1,37.4),(21.4,46.9,36.0)]
    rings=[rounded(x,z,5,5,y,samples=28) for y,x,z in profile]
    for a,b in zip(rings[:-1],rings[1:]):
        strip(m["dark"],a,b)
        for i in range(len(a)):
            j=(i+1)%len(a)
            # Solid projecting strip separated from the recessed dark sheet.
            off=a[i].copy();off[[0,2]]*=1.003
            off2=b[i].copy();off2[[0,2]]*=1.003
            beam(m["metal"],off,off2,.24)
    cap(m["roof"],rings[-1])
    for x in (-34,-11,12,35):
        m["roof"].add_box(x,21.53,0,1.25,.26,62)
    # South building facade: long silver canopy, undercroft and broad
    # vividly colored public steps photographed from HI-PARK basketball court.
    m["metal"].add_box(0,7.15,36.8,65,.72,6.4,cap_bottom=True)
    m["dark"].add_box(0,6.65,36.8,64,.2,6.15)
    m["white"].add_box(0,6.51,39.7,64,.10,.15)
    for i in range(12):
        z=38.4-i*.48
        y=.18+i*.28
        m["pave"].add_box(0,y,z,65,.31,1.05)
        for j,c in enumerate(((.78,.53,.13),(.18,.47,.61),(.56,.28,.41),(.37,.58,.50))):
            m["surface"].add_box(-24+j*16,y+.18,z,14,.05,.36,color=c)
    for x in np.linspace(-31,31,7):
        beam(m["metal"],(float(x),1.08,39.5),(float(x),4.35,32.6),.13)
    strip(m["white"],rounded(44,34,5,5,6.22,samples=28),rounded(44,34,5,5,6.30,samples=28))
    # Rectangular roofline sports hall sign represented by mounting rail,
    # separate block glyph-like panels; actual text is omitted.
    m["metal"].add_box(0,8.32,39.9,37,.15,.18)
    for x in np.linspace(-16,16,7):
        m["colors"].add_box(float(x),9.0,39.9,3.3,1.45,.20,color=(.70,.24,.11))
    write_glb(OUT/"banan-gymnasium.glb",list(m.values()),"Historic Banan Gymnasium")


def station():
    """Two elevated island platforms and their enclosing station envelope."""
    m=materials()
    # OSM east-west box 124 x 39.2 m, walls rotated 0.58 degrees.
    yaw=math.atan2(1.2,123.4)
    def box(mat,x,y,z,sx,sy,sz,color=None):
        X=x*math.cos(yaw)-z*math.sin(yaw)
        Z=x*math.sin(yaw)+z*math.cos(yaw)
        mat.add_box(X,y,Z,sx,sy,sz,yaw=yaw,cap_bottom=True,color=color)
    box(m["concrete"],0,-1.3,0,122,3,38)
    for x in np.arange(-57,58,9.5):
        for z in (-16,-5,5,16):
            box(m["concrete"],float(x),2.7,z,.88,5.4,.88)
    box(m["glass"],0,3.1,0,117,5.7,36)
    box(m["concrete"],0,6.15,0,123.7,.9,39.1)
    for s in (-1,1):
        # As photographed from the south, vertical copper-brown cladding
        # extends continuously along the mid-level concourse.
        for x in np.linspace(-60,60,118):
            box(m["colors"],float(x),8.8,s*19.45,.99,4.65,.25,color=(.37,.21,.12))
        for x in np.linspace(-59,59,31):
            box(m["metal"],float(x),13.0,s*18.4,.45,3.35,.55)
        for x in np.linspace(-58,58,24):
            box(m["dark"],float(x),3.6,s*18.15,.18,5.1,.2)
        box(m["white"],0,11.58,s*19.0,120,.07,.14)
    # Four actual monorail lanes paired by two elevated island platforms.
    for z in (-12.6,-3.9,3.9,12.6):
        box(m["concrete"],0,12.0,z,125,.73,.86)
    for z in (-8.2,8.2):
        box(m["pave"],0,12.75,z,122,.32,6.6)
        for x in np.arange(-55,56,10):
            box(m["metal"],float(x),14.9,z,.40,4.25,.40)
        box(m["white"],0,16.65,z,120,.14,.20)
    # Broad dark charcoal roof and the two pale longitudinal strips visible
    # in the complex's night aerial. The open clerestory sits below.
    box(m["roof"],0,17.85,0,124,.70,39.2)
    for z in (-7,7):
        box(m["metal"],0,18.36,z,118,.32,2.6)
    for x in np.linspace(-58,58,24):
        for z in (-19.62,19.62):
            box(m["metal"],float(x),17.85,z,.05,.72,.05)
    for s in (-1,1):
        # Street-level stairs and adjoining elevated platforms.
        for i in range(12):
            box(m["pave"],s*45,.14+i*.19,19.8-i*.42,8,.28,.84)
    write_glb(OUT/"yudong-station.glb",list(m.values()),"Yudong Station")


def circular():
    """Circular pavilion south of HI-ZONE; mapped as Moonlight e-sports."""
    m=materials()
    def ring(radius,y):
        return np.array([(radius*math.cos(a),y,radius*math.sin(a))
                         for a in np.linspace(0,2*math.pi,128,endpoint=False)])
    strip(m["concrete"],ring(19,-2.8),ring(19,.25))
    cap(m["pave"],ring(19,.25))
    strip(m["glass"],ring(18,.25),ring(18,4.4))
    columns(m["dark"],ring(18.3,.25),4.2,4)
    strip(m["metal"],ring(19.3,4.1),ring(19.3,4.6))
    strip(m["glass"],ring(18.25,4.6),ring(18.25,10.8))
    strip(m["dark"],ring(19.4,4.65),ring(19.4,10.7))
    a=ring(19.55,4.65)
    b=ring(19.55,10.7)
    # Real separated slender gold-colored uprights around curved skin.
    for i in range(len(a)):
        beam(m["colors"],a[i],b[i],.13,color=(.64,.51,.29))
        if i%4==0:
            beam(m["metal"],a[i],b[(i+3)%len(a)],.11)
    strip(m["led2"],ring(19.65,4.25),ring(19.65,4.43))
    strip(m["led"],ring(19.62,10.3),ring(19.62,10.47))
    strip(m["metal"],ring(19.7,10.65),ring(19.7,11.03))
    cap(m["roof"],ring(19.63,11.05))
    # Recessed dark flat roof / parapet.
    strip(m["metal"],ring(19.65,11.04),ring(19.65,11.5))
    strip(m["metal"],ring(19.65,11.5),ring(19.15,11.5))
    strip(m["metal"],ring(19.15,11.05),ring(19.15,11.5),inward=True)
    write_glb(OUT/"moonlight-pavilion.glb",list(m.values()),"Circular Sports Campus Pavilion")


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    arena()
    stadium()
    hall()
    station()
    circular()
