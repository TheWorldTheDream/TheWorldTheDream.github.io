#!/usr/bin/env python3
"""Rebuild Hongkou's three surveyed landmark exteriors (metres, Y-up local ENU).

OSM WGS84 footprint anchors: 11629370, 488961017 and 442978949, Geofabrik
2026-12-30. The footprint outlines below are simplified metre offsets, rounded
to 0.1 m. Facade geometry and proportions are original visual approximations
from the sources in each building dossier; no photograph is used as texture.
"""
from math import atan2, cos, hypot, pi, sin
from pathlib import Path
import json

import numpy as np

from build_region import triangulate_polygon_xz
from gltf_util import MeshBuilder, write_glb


REGION = Path(__file__).resolve().parents[1] / 'asia/china/shanghai/shanghai/hongkou'
OUT = REGION / 'landmarks'


def canonical(mid, tint=(1., 1., 1.), **kwargs):
    return MeshBuilder(mid, material_id=mid, base_color=(*tint, 1.), **kwargs)


def lamp(name, rgb):
    return MeshBuilder(name, base_color=(*rgb, 1.), emissive=rgb, metallic=.1, roughness=.5)


def rect(w, d):
    return np.array([[-w/2, d/2], [w/2, d/2], [w/2, -d/2], [-w/2, -d/2]], dtype=float)


def rotate(ring, angle, cx=0, cz=0):
    return np.asarray(ring) @ np.array([[cos(angle), sin(angle)], [-sin(angle), cos(angle)]]) + [cx, cz]


def clockwise(ring):
    ring = np.asarray(ring)
    a = np.sum(ring[:,0] * np.roll(ring[:,1], -1) - ring[:,1] * np.roll(ring[:,0], -1))
    return ring if a < 0 else ring[::-1]


def slab(mat, ring, y, bottom=False):
    ring = clockwise(ring)
    tris = np.asarray(triangulate_polygon_xz([tuple(p) for p in ring]), dtype=np.uint32)
    pos = np.column_stack((ring[:,0], np.full(len(ring),y), ring[:,1]))
    # The shared ear clipper may return either winding; explicitly orient for Y-up.
    for i, tri in enumerate(tris):
        p = pos[tri]
        if (np.cross(p[1]-p[0],p[2]-p[0])[1] > 0) == bottom:
            tris[i] = tri[::-1]
    mat.add_mesh(pos, tris.ravel(), uv=ring/6.)


def edge(mat, a, b, ya, yb):
    w = np.linalg.norm(b-a)
    mat.add_quad((a[0],ya,a[1]),(b[0],ya,b[1]),(b[0],yb,b[1]),(a[0],yb,a[1]),
                 (0,0),(w/6,0),(w/6,(yb-ya)/6),(0,(yb-ya)/6))


def prism(mat, ring, y0, y1, cap=True):
    ring = clockwise(ring)
    for a,b in zip(ring,np.roll(ring,-1,axis=0)):
        edge(mat,a,b,y0,y1)
    if cap:
        slab(mat,ring,y1)
        slab(mat,ring,y0, bottom=True)


def trim_band(mat, ring, y, height, projection=.16):
    ring = clockwise(ring)
    center = ring.mean(axis=0)
    r = ring-center
    r = ring + projection*r/np.maximum(1., np.linalg.norm(r,axis=1)[:,None])
    prism(mat,r,y,y+height)


def face_rows(wall, trim, glass, illum, a, b, y0, y1, levels, spacing=3.4,
              reveal=.30, opening=(.61,.59), accent=False):
    """Physically recessed window bays with stone/brick surrounds and sashes."""
    a,b=np.asarray(a),np.asarray(b)
    width=float(np.linalg.norm(b-a))
    if width<1.1:
        edge(wall,a,b,y0,y1)
        return
    u=(b-a)/width
    n=np.array([-u[1],u[0]]) # outward for clockwise ring
    alpha=atan2(u[1],u[0])
    nb=max(1,round(width/spacing))
    bay=width/nb
    dy=(y1-y0)/levels
    def p(x,y,d=0.):
        xz=a+x*u+d*n
        return (float(xz[0]),float(y),float(xz[1]))
    def q(m, x0,x1,z0,z1,d=0.):
        m.add_quad(p(x0,z0,d),p(x1,z0,d),p(x1,z1,d),p(x0,z1,d),
                   (x0/5,z0/5),(x1/5,z0/5),(x1/5,z1/5),(x0/5,z1/5))
    for floor in range(levels):
        base=y0+floor*dy
        top=base+dy
        l=base+dy*(1-opening[1])*.44
        h=l+dy*opening[1]
        for j in range(nb):
            x0=j*bay
            x1=x0+bay
            s=x0+bay*(1-opening[0])/2
            t=x1-bay*(1-opening[0])/2
            q(wall,x0,x1,base,l)
            q(wall,x0,x1,h,top)
            q(wall,x0,s,l,h)
            q(wall,t,x1,l,h)
            # Four jambs face into the opening.
            wall.add_quad(p(s,l,0),p(s,h,0),p(s,h,-reveal),p(s,l,-reveal))
            wall.add_quad(p(t,l,-reveal),p(t,h,-reveal),p(t,h,0),p(t,l,0))
            wall.add_quad(p(s,l,-reveal),p(t,l,-reveal),p(t,l,0),p(s,l,0))
            wall.add_quad(p(s,h,0),p(t,h,0),p(t,h,-reveal),p(s,h,-reveal))
            q(glass,s,t,l,h,-reveal)
            # Metal sash bars and projecting stone lintel / sill.
            for xx in (s+.09,t-.09):
                q(trim, xx-.045,xx+.045,l,h,-reveal+.045)
            trim.add_box(*p((s+t)/2,(l+h)/2,-reveal+.045),.09,h-l,.09,yaw=alpha)
            q(trim,s,t,h-.105,h,-reveal+.04)
            trim.add_box(*p((s+t)/2,l-.055,.095),t-s+.22,.11,.25,yaw=alpha)
            trim.add_box(*p((s+t)/2,h+.06,.075),t-s+.18,.12,.20,yaw=alpha)
            if illum and (j+floor*3)%5==1:
                illum.add_box(*p((s+t)/2,h-.14,-reveal+.12),min(t-s-.18,.7),.09,.055,yaw=alpha)
        if accent:
            trim.add_box(*p(width/2,top-.12,.08),width,.18,.19,yaw=alpha)


def facade_tier(ring,y0,y1,levels,wall,trim,glass,illum,roof,spacing=3.4,opening=(.59,.60)):
    ring=clockwise(ring)
    for a,b in zip(ring,np.roll(ring,-1,axis=0)):
        face_rows(wall,trim,glass,illum,a,b,y0,y1,levels,spacing,opening=opening,accent=True)
    slab(roof,ring,y1)
    trim_band(trim,ring,y1-.28,.33,.22)


def mansions():
    brick=canonical('mat_concrete_architectural',(.46,.29,.18),roughness=.92)
    granite=canonical('mat_stone_travertine_warm',(.47,.36,.30),roughness=.89)
    cornice=canonical('mat_stone_travertine_warm',(.62,.45,.30))
    glass=canonical('mat_glass_clear_structural',(.46,.44,.38))
    roof=canonical('mat_concrete_architectural',(.42,.36,.31))
    warm=lamp('broadway_mansions_luminaires',(1.,.74,.33))
    led=lamp('mat_led_accent_secondary',(1.,.70,.36))
    angle=0.176
    # Low podium follows the mapped chamfered corners.
    base=np.array([[-36.6,.2],[-28.9,10.8],[24.2,20.0],[33.8,13.9],[36.2,-.7],[30.1,-10.2],[-23.9,-20.3],[-33.8,-13.1]])
    prism(granite,base,-2.6,.4)
    facade_tier(base,.4,7.5,2,granite,cornice,glass,warm,roof,spacing=4.7,opening=(.76,.70))
    # Shallow recesses articulate the four wings. The central axis remains
    # vertical while the end wings step back after the tenth storey.
    def wing(w,d):
        x,z=w/2,d/2
        d0=z*.79
        return rotate([(-x,d0),(-x*.43,d0),(-x*.43,z),(x*.43,z),(x*.43,d0),(x,d0),
                       (x,-d0),(x*.43,-d0),(x*.43,-z),(-x*.43,-z),(-x*.43,-d0),(-x,-d0)],angle)
    tiers=[(68,32,7.5,34.3,8),(61,30,34.3,41.0,2),(54,28,41,47.7,2),
           (47,26,47.7,54.4,2),(40,24,54.4,61.1,2),(33,23,61.1,67.8,2),(28,21,67.8,76.7,2)]
    for w,d,lo,hi,n in tiers:
        ring=wing(w,d)
        facade_tier(ring,lo,hi-.55,n,brick,cornice,glass,warm,roof,spacing=3.35)
        prism(brick,ring,hi-.55,hi-.22)
        trim_band(cornice,ring,hi-.48,.55,.26)
        # Geometric Art Deco parapet friezes, rhythmic pilaster ends and grazing lamps.
        for a,b in zip(ring,np.roll(ring,-1,axis=0)):
            width=np.linalg.norm(b-a)
            if width<1.5: continue
            u=(b-a)/width;nor=np.array([-u[1],u[0]])
            for j in range(max(2,int(width/.85))):
                q=a+(j+.5)*width/max(2,int(width/.85))*u+.20*nor
                cornice.add_box(q[0],hi-.25,q[1],.35,.36,.16,yaw=atan2(u[1],u[0]))
            for j in range(max(1,int(width/4.5))):
                q=a+(j+.5)*width/max(1,int(width/4.5))*u+.15*nor
                led.add_box(q[0],hi-.58,q[1],.30,.085,.20,yaw=atan2(u[1],u[0]))
    # Northern/southern service entrance canopy, stone steps and roof equipment.
    for zz in (16.5,-16.5):
        q=rotate([(0,zz)],angle)[0]
        granite.add_box(q[0],3.95,q[1],13,.32,4,yaw=angle)
        for xx in (-5.5,5.5):
            p=rotate([(xx,zz+np.sign(zz))],angle)[0]
            cornice.add_box(p[0],1.9,p[1],.58,3.8,.58,yaw=angle)
        for j in range(4):
            p=rotate([(0,zz+np.sign(zz)*(1.7+.30*j))],angle)[0]
            granite.add_box(p[0],.12*(4-j),p[1],13.5,.24*(4-j),.44,yaw=angle)
    return [brick,granite,cornice,glass,roof,warm,led]


def post_office():
    stone=canonical('mat_stone_travertine_warm',(.70,.63,.54))
    base=canonical('mat_concrete_architectural',(.62,.55,.48))
    corn=canonical('mat_stone_travertine_warm',(.88,.80,.67))
    glass=canonical('mat_glass_clear_structural',(.46,.50,.46))
    roof=canonical('mat_concrete_architectural',(.40,.37,.31))
    copper=canonical('mat_metal_anodized_silver',(.22,.49,.37),metallic=.55)
    iron=canonical('mat_metal_champagne_bronze',(.55,.49,.38))
    clock=MeshBuilder('post_clock_face',base_color=(.84,.85,.73,1.),roughness=.65)
    warm=lamp('post_office_luminaires',(1,.77,.41))
    led=lamp('mat_led_accent_secondary',(1.,.77,.42))
    ring=clockwise([[-62.3,4.4],[-27.2,50.7],[44.5,13.2],[49.9,2.9],[45.1,-45.6],[34.2,-51.3],[-39.7,-12.8]])
    prism(base,ring,-2.6,.8)
    # Exterior of four occupied levels; recessed perimeter bays and strong cornice.
    facade_tier(ring,.8,7.2,1,stone,corn,glass,warm,roof,spacing=4.6,opening=(.67,.71))
    facade_tier(ring,7.2,23.7,3,stone,corn,glass,warm,roof,spacing=3.7,opening=(.60,.63))
    trim_band(base,ring,5.7,.50,.45)
    trim_band(corn,ring,22.9,1.05,.70)
    trim_band(corn,ring,24.0,.65,.48)
    # U-shaped courtyard is represented by a lowered atrium roof, perimeter
    # balustrade and inset clerestory (ground-level plan hidden at gameplay LOD).
    inner=ring*.48
    trim_band(base,inner,24.65,.43,.20)
    prism(glass,inner*.91,24.6,25.15)
    for a,b in zip(inner,np.roll(inner,-1,axis=0)):
        u=(b-a)/np.linalg.norm(b-a)
        for i in range(max(2,int(np.linalg.norm(b-a)/3.2))):
            p=a+(i+.5)*np.linalg.norm(b-a)/max(2,int(np.linalg.norm(b-a)/3.2))*u
            iron.add_box(p[0],25.22,p[1],.23,.18,.23)
    # River and street-side giant Corinthian order. Count follows the
    # documented total of nineteen. Photo places the short corner under the clock.
    fronts=[(np.array([-27.2,50.7]),np.array([44.5,13.2]),12),
            (np.array([49.9,2.9]),np.array([45.1,-45.6]),7)]
    for a,b,count in fronts:
        u=(b-a)/np.linalg.norm(b-a)
        # The exterior outline is clockwise; the left-hand normal faces the street.
        n=np.array([-u[1],u[0]])
        for j in range(count):
            q=a+u*((j+.5)*np.linalg.norm(b-a)/count)+n*.92
            x,z=q
            corn.add_box(x,7.2,z,1.72,.40,1.72)
            corn.add_cylinder(x,7.4,z,.73,.65,.47,16)
            stone.add_cylinder(x,7.87,z,.58,.50,13.15,20,cap_top=False)
            # Flutes are shallow ribs on columns. No painted line substitutes.
            for k in range(16):
                t=k*2*pi/16
                corn.add_tube((x+.56*cos(t),8.0,z+.56*sin(t)),(x+.48*cos(t),20.75,z+.48*sin(t)),.055,5)
            corn.add_cylinder(x,20.7,z,.53,.80,.52,16)
            corn.add_cylinder(x,21.22,z,.80,.62,.49,16)
            corn.add_box(x,21.83,z,1.45,.31,1.45)
            for k in range(8):
                t=k*2*pi/8
                corn.add_tube((x+.45*cos(t),20.96,z+.45*sin(t)),(x+.72*cos(t),21.53,z+.72*sin(t)),.10,6)
            warm.add_box(x,6.98,z,.18,.13,.18)
    # Corner composition with clock stage 26–34 m, four Ionic pairs,
    # ogee-like oxidized copper crown and finial, excluding the flagpole.
    tx,tz=40.0,5.2
    angle=-.46
    def R(w,d): return rotate(rect(w,d),angle,tx,tz)
    prism(stone,R(18.5,16.4),23.5,27.0)
    trim_band(corn,R(18.5,16.4),26.7,.55,.40)
    ring1=R(12.8,12.8)
    prism(stone,ring1,27.0,34.0)
    trim_band(corn,ring1,33.65,.65,.33)
    for a,b in zip(ring1,np.roll(ring1,-1,axis=0)):
        u=(b-a)/np.linalg.norm(b-a); n=np.array([-u[1],u[0]])
        center=(a+b)/2+n*.15
        # Raised clock surround and twelve engraved time marks.
        rad=2.18
        def C(dy,dx,depth):
            q=center+u*dx+n*depth
            return (q[0],30.6+dy,q[1])
        for k in range(40):
            t0=k*2*pi/40;t1=(k+1)*2*pi/40
            p0,p1,p2=C(0,0,.12),C(rad*cos(t0),rad*sin(t0),.12),C(rad*cos(t1),rad*sin(t1),.12)
            vertices=np.array([p0,p1,p2])
            if np.dot(np.cross(vertices[1]-vertices[0],vertices[2]-vertices[0]),[n[0],0,n[1]])<0:
                vertices=vertices[[0,2,1]]
            clock.add_mesh(vertices,np.array([0,1,2],dtype=np.uint32))
        for k in range(12):
            a0=k*2*pi/12
            iron.add_tube(C(1.68*cos(a0),1.68*sin(a0),.16), C(1.98*cos(a0),1.98*sin(a0),.16),.08,6)
        iron.add_tube(C(0,0,.18),C(.96,1.22,.18),.09,8)
        iron.add_tube(C(0,0,.20),C(1.55,-.54,.20),.075,8)
        for k in range(32):
            t0=k*2*pi/32;t1=(k+1)*2*pi/32
            corn.add_tube(C(2.27*cos(t0),2.27*sin(t0),.19),C(2.27*cos(t1),2.27*sin(t1),.19),.12,6)
    prism(stone,R(8.4,8.4),34.2,34.4)
    facade_tier(R(8.4,8.4),34.4,42.2,2,stone,corn,glass,warm,roof,spacing=3.9,opening=(.64,.73))
    for a,b in zip(R(9.6,9.6),np.roll(R(9.6,9.6),-1,axis=0)):
        for k in (.18,.82):
            q=a+(b-a)*k
            corn.add_cylinder(q[0],34.5,q[1],.42,.35,7.45,12)
            corn.add_box(q[0],42.1,q[1],.91,.43,.91)
    prism(corn,R(11.,11.),42.6,43.3)
    # Four curved hips merge to the copper finial; dome profile is scalloped.
    profile=[(4.6,43.3),(4.9,44.1),(4.42,45.1),(3.50,46.4),(2.67,47.45),(1.57,48.30),(.78,49.0),(.45,49.65)]
    # Round stepped copper crown in twelve facets, matching its bell silhouette.
    copper.add_lathe(tx,tz,profile,segments=28,flip_winding=False)
    copper.add_cylinder(tx,49.65,tz,.48,.22,.78,16,cap_top=True)
    copper.add_cylinder(tx,50.43,tz,.22,.08,.73,12,cap_top=True)
    # Entry stair on the eastern corner and recessed porch columns.
    for j in range(4):
        p=rotate([(0,8.3+j*.42)],angle,tx,tz)[0]
        base.add_box(p[0],.14*(4-j),p[1],12.2,.28*(4-j),.47,yaw=angle)
    for side in (-1,1):
        p=rotate([(side*6.7,6.7)],angle,tx,tz)[0]
        warm.add_box(p[0],7.3,p[1],.32,.15,.32)
    # Geometric approximations to stone statuary flanking the tower.
    for side in (-1,1):
        p=rotate([(side*8.7,6.5)],angle,tx,tz)[0]
        corn.add_box(p[0],25.50,p[1],3.25,.55,2.65,yaw=angle)
        for j in (-1,0,1):
            x,z=p+np.array([j*.8*cos(angle),j*.8*sin(angle)])
            corn.add_cylinder(x,25.78,z,.35,.25,1.50,10)
            corn.add_cylinder(x,27.28,z,.25,.24,.45,10)
            corn.add_tube((x-.19,26.7,z),(x+.4,27.2,z),.11,8)
    return [stone,base,corn,glass,roof,copper,iron,clock,warm,led]


def magnolia():
    glass=canonical('mat_glass_clear_structural',(.69,.87,.97))
    silver=canonical('mat_metal_anodized_silver',(.83,.88,.91))
    conc=canonical('mat_concrete_architectural',(.58,.65,.67))
    dark=canonical('mat_metal_anodized_silver',(.40,.48,.53))
    plaza=canonical('mat_stone_granite_plaza',(.82,.86,.88))
    led=lamp('mat_led_accent_primary',(.46,.82,1.))
    secondary=lamp('mat_led_accent_secondary',(.98,.82,.57))
    angle=.23
    count=48
    # Rounded, diagonally oriented quadrilateral derived from the OSM polygon.
    # Floor plates open subtly to the middle before closing to the flower crown.
    def floor_ring(y):
        t=y/319.5
        factor=.91+.23*sin(pi*t)**.83-.15*t
        a=-np.arange(count)*2*pi/count
        ca=np.cos(a);sa=np.sin(a)
        q=np.column_stack((27.2*factor*np.sign(ca)*np.abs(ca)**.68,
                            37.4*factor*np.sign(sa)*np.abs(sa)**.68))
        return rotate(q,angle)
    # Ground-level recessed transparent volume and foundation.
    r0=floor_ring(0)
    prism(conc,r0,-2.6,0)
    trim_band(plaza,r0,0,.35,.70)
    def tower_y(y,offset=0):
        r=floor_ring(y)
        n=r/np.linalg.norm(r,axis=1)[:,None]
        return r+n*offset
    def P(r,i,y):
        p=r[i%count]
        return (p[0],y,p[1])
    levels=np.linspace(0.35,303.0,67)
    for j,(lo,hi) in enumerate(zip(levels[:-1],levels[1:])):
        a=floor_ring(lo);b=floor_ring(hi)
        for i in range(count):
            # Curving panel glazing behind actual horizontal fins and mullions.
            glass.add_quad(P(a,i,lo),P(a,i+1,lo),P(b,i+1,hi),P(b,i,hi),
                            (0,lo/7),(1,lo/7),(1,hi/7),(0,hi/7))
            if i%3==0:
                m=tower_y(lo,.10)[i]; n=tower_y(hi,.10)[i]
                silver.add_tube((m[0],lo,m[1]),(n[0],hi,n[1]),.095,5)
        # Silver perforated sunshades are represented by slender, projecting
        # continuous geometric horizontal blades, preserving the real flowing silhouette.
        for f in (.16,.93):
            y=lo+(hi-lo)*f
            outer=tower_y(y,.52)
            inside=tower_y(y,.04)
            for i in range(count):
                k=(i+1)%count
                silver.add_quad(P(inside,i,y+.095),P(outer,i,y+.095),P(outer,k,y+.095),P(inside,k,y+.095))
                silver.add_quad(P(outer,i,y-.095),P(outer,k,y-.095),P(outer,k,y+.095),P(outer,i,y+.095))
                silver.add_quad(P(inside,k,y-.095),P(outer,k,y-.095),P(outer,i,y-.095),P(inside,i,y-.095))
                # Media facade linear LEDs on the river-facing sides.
                if f==.93 and j>1 and (i<13 or i>=37):
                    a0=P(outer,i,y-.142);a1=P(outer,k,y-.142)
                    led.add_quad(a0,a1,(a1[0],y-.09,a1[2]),(a0[0],y-.09,a0[2]))
        if j%11==0:
            trim_band(dark,floor_ring(hi),hi-.46,.41,.13)
    # The flower-like crown has raised corners and central valleys. Horizontal
    # ribbons are continuous; inside lies the helipad deck and a screen.
    crown=floor_ring(303)
    phi=-np.arange(count)*2*pi/count
    ytop=313.2+6.3*(1-np.cos(4*phi))/2
    # Seven petals are a structural fact; their small offsets softly break the
    # otherwise symmetrical scallop, as seen in the photographed crown.
    ytop -= .35*(1+np.sin(phi*7))
    ytop*=319.5/float(ytop.max())
    for f in np.linspace(0,1,10):
        r=crown*(1-.075*f)
        y=303+(ytop-303)*f
        for i in range(count):
            k=(i+1)%count
            p=(r[i,0],y[i],r[i,1]); q=(r[k,0],y[k],r[k,1])
            silver.add_tube(p,q,.17,5)
            if f>=.45:
                secondary.add_tube((p[0]*1.002,p[1]-.16,p[2]*1.002),
                                   (q[0]*1.002,q[1]-.16,q[2]*1.002),.065,5)
    for i in range(count):
        k=(i+1)%count
        # Alternation provides physical framing and glazed media screen beneath upper rim.
        ri=crown[i]*.925;rk=crown[k]*.925
        glass.add_quad(P(crown,i,303),P(crown,k,303),(rk[0],ytop[k],rk[1]),(ri[0],ytop[i],ri[1]))
        if i%2==0:
            silver.add_tube(P(crown,i,303),(ri[0],ytop[i],ri[1]),.25,6)
    slab(conc, crown*.90,308.0)
    # Helipad within the sculpted perimeter, modest safety railing and rooftop equipment.
    conc.add_cylinder(0,308.0,0,10.2,10.2,.20,48)
    for f in (-1,1):
        silver.add_box(f*2.3,308.25,0,.28,.08,7.5)
    silver.add_box(0,308.25,0,4.6,.08,.28)
    for xx in (-13.5,13.5):
        for zz in (-6,6):
            dark.add_box(xx,309.05,zz,3.4,1.6,4.8)
    # Building entry glass awning and stair, kept within the mapped shaft footprint.
    for zz in (-24.,24.):
        c=rotate([(0,zz)],angle)[0]
        glass.add_box(c[0],5.8,c[1],18,.23,7,yaw=angle)
        silver.add_box(c[0],5.51,c[1],18,.12,7.0,yaw=angle)
        for xx in (-7,7):
            p=rotate([(xx,zz)],angle)[0]
            silver.add_cylinder(p[0],.25,p[1],.33,.33,5.1,12)
        for j in range(4):
            p=rotate([(0,zz+np.sign(zz)*(1.55+j*.32))],angle)[0]
            plaza.add_box(p[0],.12*(4-j),p[1],18,.24*(4-j),.36,yaw=angle)
    return [glass,silver,conc,dark,plaza,led,secondary]


def main():
    for slug,builder in [('broadway-mansions',mansions),('shanghai-general-post-office',post_office),
                         ('white-magnolia-plaza',magnolia)]:
        stats=write_glb(OUT/f'{slug}.glb',builder(),scene_name=slug)
        print(slug, json.dumps(stats))

if __name__=='__main__':
    main()
