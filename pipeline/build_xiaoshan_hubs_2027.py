#!/usr/bin/env python3
"""Rebuild Xiaoshan transport and water landmarks and the first exhibition phase.
Inputs are the region archive, existing WGS84 pivots and the dated survey notes.
Writes the selected models, individual dossiers and a merge patch only.
"""
import argparse
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
import zipfile

import numpy as np
import shapely as sh
from shapely.affinity import rotate
from shapely.geometry import Point, Polygon, box

from build_region import LocalENU
from build_san_francisco_ferry_landmarks import local_geom, edges, roof, solid, wall, band, xyz
from build_san_francisco_salesforce_core import beam
from gltf_util import REPO_ROOT, MeshBuilder, write_glb
from sync_building_provenance import inspect_glb_provenance
from photo_quality import quality_status

ROOT = REPO_ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'
RAW = REPO_ROOT/'raw-sources/hangzhou/xiaoshan'
REGISTRY = ROOT/'landmarks/registry.json'
NOTES = Path(__file__).with_name('xiaoshan_hub_survey.json')
SURVEY = '2027-01-01'
BRIDGE = 'qiantang-bridge'
WATER = 'china-water-museum'
TRAIN = 'hangzhou-south-station'
AIR = 'xiaoshan-intl-airport'
EXPO = 'hangzhou-grand-convention-center'
array = np.array


def read(p):
    return json.loads(p.read_text())


def put(p, data):
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n')


def palette():
    def mat(name,c,e=(0,0,0)):
        return MeshBuilder('mat_'+name,base_color=(*c,1),emissive=e,normal_scale=.15)
    return dict(
        light=mat('metal_anodized_silver',(.94,.97,1)),
        metal=mat('metal_anodized_silver',(.55,.63,.69)),
        dark=mat('metal_anodized_silver',(.17,.225,.28)),
        glass=mat('glass_clear_structural',(.16,.38,.51),(.036,.064,.081)),
        sky=mat('glass_clear_structural',(.45,.66,.76),(.080,.119,.148)),
        stone=mat('stone_travertine_warm',(.84,.80,.72)),
        base=mat('concrete_architectural',(.65,.65,.62)),
        gold=mat('metal_champagne_bronze',(.93,.685,.31)),
        red=mat('metal_anodized_silver',(.81,.15,.055)),
        led=mat('led_accent_primary',(1,.87,.60),(1,.72,.39)),
        cool=mat('led_accent_secondary',(.47,.83,1),(.28,.67,1)),
        blue=mat('metal_anodized_silver',(.077,.432,.74)),
        cyan=mat('metal_anodized_silver',(.245,.652,.84)),
        wood=mat('metal_champagne_bronze',(.588,.35,.18)))


def shell(m,g,h,step=4.8,tiers=3,base=-7.,sill=.4):
    """Glazed inner wall and metal outer mullions follow the actual ring."""
    solid(m['base'],m['stone'],g,base,sill)
    for a,b in edges(g):
        d=b-a
        ln=np.linalg.norm(d)
        t=d/ln
        v=array([-t[1],t[0]])
        wall(m['glass'],a,b,sill,h)
        if ln<.45:
            continue
        for y in np.linspace(sill,h,tiers+1)[1:]:
            band(m['metal'],a+v*.064,b+v*.064,y-.14,.25,.24)
        count=max(1,round(ln/step))
        for j in range(count):
            c=a+d*j/count+v*.092
            band(m['light'],c-t*.085,c+t*.085,(sill+h)*.5,h-sill,.25)
        if ln>10:
            band(m['led'],a+v*.19,b+v*.19,h-.47,.101,.095)
    roof(m['metal'],g,h)


def polyline(m,pts,r=.09,segments=6):
    for p,q in zip(pts,pts[1:]):
        if np.linalg.norm(array(p)-array(q))>.025:
            m.add_tube(p,q,r,segments)


def station(m,gs):
    # Eight-degree rail axis is measured from the long east platform road.
    # At origin (120.28936, 30.17468) the hall lies between x=-67 and x=192.
    g=gs[544319841]
    shell(m,g,27.6,3.2,6)
    for a,b in edges(g):
        d=b-a
        length=np.linalg.norm(d)
        n=array([-d[1],d[0]])/length
        if length<14:
            continue
        for j in range(round(length/12)):
            q=a+d*(j+.5)/round(length/12)+n*.72
            m['light'].add_cylinder(*xyz(q,-.2),.68,.81,23.7,12)
            for s in (-1,1):
                beam(m['light'],xyz(q,21),xyz(q+s*4*d/length,28.45),.54,.48)
    # The two dated aircraft views show a broad, shallow roof with paired
    # dark strips and seven long narrow canopies, not a five-wave vault.
    for x in np.linspace(-52,177,10):
        m['light'].add_box(x,28.13,1.,25.5,1.1,139)
        for dx in (-5.4,5.4):
            m['dark'].add_box(x+dx,28.75,1.,9.15,.21,129.8)
            for z in np.linspace(-59,61,11):
                m['glass'].add_box(x+dx,28.91,z,8.81,.18,11.36)
            for z in np.arange(-62.,65.,2.4):
                m['metal'].add_box(x+dx,29.027,z,8.88,.09,.08)
    for i,x in enumerate([-16,4,32,61,93,122,150]):
        half=226 if i<3 else 258
        m['base'].add_box(x,1.75,0,13.9,4.7,half*2)
        for zsign in (-1,1):
            length=half-67
            middle=zsign*(half+67)/2
            m['light'].add_box(x,11.1,middle,14.8,.54,length)
            for dx in (-3.28,3.28):
                m['glass'].add_box(x+dx,11.45,middle,5.15,.25,length-7)
            for k in np.arange(76.,half-3,12):
                z=zsign*k
                m['metal'].add_box(x,11.65,z,12.89,.13,.33)
                m['base'].add_box(x,6.9,z,.66,8.02,.67)
                for dx in (-5.9,5.9):
                    beam(m['metal'],(x,8.1,z),(x+dx,10.88,z),.24,.27)
                m['led'].add_box(x,10.721,z,11.3,.091,.135)
    for i in (606762969,606762973):
        q=gs[i]
        if i==606762969:
            q=q.difference(g)
        solid(m['base'],m['dark'],q,-5.,9.57)
        for a,b in edges(q):
            band(m['light'],a,b,9.98,.8,.23)
    # Separate levels, warm signage fascia, glazed upper doors and canopies.
    for x,s in [(-66.,-1),(191.,1)]:
        m['dark'].add_box(x+s*1.8,12.61,.9,2.8,1.26,47)
        m['light'].add_box(x+s*4.4,26.91,.9,9.9,.81,123)
        m['red'].add_box(x+s*1.8,18.25,1,1.64,1.83,19.2)
        for z in np.arange(-20,22,1.65):
            m['light'].add_box(x+s*1.7,10.99,z,.14,2.97,.11)
        for z in np.arange(-59,60,1.37):
            m['metal'].add_box(x+s*4.4,26.37,z,9.83,.31,.18)
        m['led'].add_box(x+s*9.31,26.7,1,.17,.16,120)


def air(m,gs):
    # +/- 27.25 degrees aligns T4's north and south connectors with the
    # local axes. The public OSM outline includes the fixed bridge fingers.
    for key,h in ((16330394,20.7),(775893371,22.),(775893373,23.8),
                  (775896972,11.),(1165474208,10.5),(1168236196,11.)):
        g=gs[key]
        shell(m,g,h,7.7,2)
        for a,b in edges(g):
            if np.linalg.norm(b-a)>16:
                band(m['light'],a,b,h-.19,.75,1.45)
        if key in (775893373,16330394,775893371):
            for line in np.arange(g.bounds[0]+5,g.bounds[2],7.1):
                stripe=g.intersection(sh.LineString([(line,-500),(line,610)]))
                for part in sh.get_parts(stripe):
                    if part.length>4.:
                        a,b=array(part.coords)[[0,-1]]
                        band(m['light'],a,b,h+.16,.34,1.1)
    g=gs[776023304]
    shell(m,g,13.62,8.8,2)
    # A pinched, flared main hall sits within the mapped north and south
    # concourses. Ruled sections keep the roof over its concave side walls.
    def bounds(z):
        t=(z-156.)/230.
        return -290-48*t*t,-75+26*t*t
    def point(s,z):
        x0,x1=bounds(z)
        x=x0+(x1-x0)*s
        h=31.5+6.9*(2*s-1)**2+1.3*np.cos((z+74)*np.pi/115)
        return array([x,h,z])
    zs=np.linspace(-68,388,33)
    for z0,z1 in zip(zs[:-1],zs[1:]):
        for j in range(20):
            s,t=j/20,(j+1)/20
            p,q,r,w=point(s,z0),point(t,z0),point(t,z1),point(s,z1)
            m['light'].add_quad(p,w,r,q)
            beam(m['metal'],p+[0,.07,0],w+[0,.07,0],.135,.116)
        for s in (0,1):
            a,b=point(s,z0),point(s,z1)
            beam(m['led'],a,b,.28,.35)
            c,d=a[[0,2]],b[[0,2]]
            if s==1:
                c,d=d,c
            wall(m['glass'],c,d,13.6,min(a[1],b[1])-.1)
            beam(m['light'],a-[0,.71,0],b-[0,.71,0],1.59,2.05)
            beam(m['metal'],xyz(c,13.6),xyz(c,min(a[1],b[1])),.49,.58)
    for z in (-68,388):
        for k in range(20):
            a,b=point(k/20,z),point((k+1)/20,z)
            if z<0:
                a,b=b,a
            m['glass'].add_quad(xyz(a[[0,2]],13.6),xyz(b[[0,2]],13.6),b,a)
            beam(m['light'],a,b,.68,.89)
    # Windmemories, 2026-04-25. Petal soffits expand at the column heads
    # around rounded rooflights. Do not place aircraft at invented stands.
    for z in np.arange(-49,380,34):
        for k in range(6):
            x,y,_=point((k+.5)/6,z)
            m['light'].add_cylinder(x,13.4,z,.71,.95,y-20.,10)
            m['light'].add_cylinder(x,y-6.6,z,.95,6.4,6.6,12)
            m['sky'].add_cylinder(x,y-.07,z,5.97,5.43,.86,12)
            m['cool'].add_cylinder(x,y+.76,z,4.51,4.41,.11,12)
    # The mapped tapered tower plinth, not the terminal centre.
    p=gs[1177045534].centroid
    x,z=p.x,p.y
    for y0,y1,r0,r1,key in [(-6,4,8,8,'base'),(4,66,6.83,4.49,'light'),
                              (66,73,4.49,9.16,'metal'),(73,77,9.16,9.16,'dark'),
                              (77,82,9.16,11.88,'glass'),(82,83,12.3,12.3,'light'),
                              (83,87,5.8,4.8,'metal'),(87,99.5,.49,.13,'red')]:
        m[key].add_cylinder(x,y0,z,r0,r1,y1-y0,24)
    for k in range(24):
        a=math.pi*k/12
        v=array([np.cos(a),np.sin(a)])
        c=array([x,z])
        beam(m['metal'],xyz(c+v*9.23,77),xyz(c+v*11.96,82),.19,.26)
    m['led'].add_cylinder(x,98.96,z,.46,.46,.54,12)


def museum(m,gs):
    # OSM's octagon locates the tower core. The tiered plinth outside
    # this ring has no mapped wall line. Its radii are visual estimates.
    c=gs[486375229].centroid
    x,z=c.x,c.y
    def ring(r,y,mat,h,top_r=None,steps=64):
        m[mat].add_cylinder(x,y,z,r,top_r if top_r else r,h,steps)
    ring(62,-6,'base',7.8)
    for i in range(7):
        r=60.5-i*2.48
        h=1.8+i*2.43
        ring(r,h,'stone',2.26)
        ring(r+.37,h+2.26,'metal',.17)
        ring(r+.22,h+1.9,'led',.12)
    # Entrance fan, whose glass slopes to meet the broad south forecourt.
    def fan(theta,r,y):
        return (x+np.sin(theta)*r,y,z+np.cos(theta)*r)
    for k in range(26):
        t=-.55+1.10*k/26
        t1=t+1.10/26
        p=fan(t,61.9,1.81)
        q=fan(t1,61.9,1.81)
        u=fan(t,45,18.87)
        v=fan(t1,45,18.87)
        m['glass'].add_quad(p,q,v,u)
        beam(m['metal'],p,u,.27,.28)
        for j in range(8):
            y=2+j*2.07
            beam(m['metal'],fan(t,63.91-y,y),fan(t1,63.91-y,y),.18,.18)
    m['base'].add_box(x,1.25,z+66,60,1.,17)
    m['glass'].add_box(x,4.4,z+60,19.8,5.28,5.)
    m['stone'].add_box(x,7.15,z+60,23.6,.67,10.9)
    for a in (-11.25,11.25):
        m['stone'].add_box(x+a,4.33,z+64.8,.96,5.79,1.28)
    for i in range(14):
        m['light'].add_box(x+1.45*(i-6.5),4.3,z+62.62,.11,4.89,.18)
    ring(27,18.81,'stone',3.4,24)
    # Faceted glass, slotted brise-soleil and projecting upturned eaves.
    # The lower galleries are spaced farther apart than the top courses.
    tiers=[22.2,28.3,35.5,42.8,50.2,57.2,64.2,70.4,76.4,82.,87.4,92.5,97.2,101.7]
    for j,(y,y1) in enumerate(zip(tiers[:-1],tiers[1:])):
        r=17.9-.358*j
        for k in range(8):
            angle=k*math.pi/4+.18
            def pt(t):
                return array([np.cos(t),np.sin(t)])
            a=array([x,z])+pt(angle)*r
            b=array([x,z])+pt(angle+np.pi/4)*r
            a,b=b,a
            d=b-a
            normal=array([-d[1],d[0]])/np.linalg.norm(d)
            wall(m['glass'],a,b,y,y1)
            for i in range(7):
                p=a+d*i/7+normal*.12
                beam(m['metal'],xyz(p,y),xyz(p,y1),.124,.22)
                beam(m['sky'],xyz(p+normal*.18,y+.19),xyz(p+normal*.18,y1-.23),.302,.079)
            for frac in (.18,.70):
                band(m['metal'],a+normal*.20,b+normal*.20,y+(y1-y)*frac,.18,.18)
            eave=[]
            for i in range(9):
                t=i/8
                p=a+d*t
                out=(p-[x,z])*(1+2.83/r)+[x,z]
                eave.append((xyz(p,y1-.69),xyz(out,y1-.45+.81*(2*t-1)**4)))
            for i,((p,q),(s,t)) in enumerate(zip(eave[:-1],eave[1:])):
                m['metal'].add_quad(p,q,t,s)
                beam(m['light'],p,q,.11,.14)
                beam(m['cool'] if j%2 else m['led'],q,t,.14,.16)
    ring(14.5,101.5,'sky',9.,4.88,16)
    ring(5.22,110.41,'dark',1.36,5.22,16)
    ring(1.42,111.7,'gold',17.2,.081,16)
    for i in range(13):
        ring(2.1-i*.128,112.2+i*1.07,'gold',.41,1.6-.10*i,16)
        ring(1.91-i*.126,112.65+i*1.07,'led',.14,steps=16)


def bridge(m,gs):
    """The photographed first girder assembly as at 2026-09-18.
    The old superstructure had been removed. The working trestle is
    deliberately open-ended and there is no driveable river crossing.
    """
    def b(mat,x,y,z,dx,dy,dz):
        m[mat].add_box(x,y,z,dx,dy,dz,cap_bottom=True)
    def brace(mat,p,q,size):
        beam(m[mat],p,q,size,size)
    # Steel pipe piles, diagonal bracing and paired perimeter trusses.
    def trestle(start,stop,z,width):
        n=round((stop-start)/7)
        xs=np.linspace(start,stop,n+1)
        b('dark',(stop+start)/2,6.98,z,stop-start,.58,width)
        for i,x in enumerate(xs):
            for s in [-1,1]:
                q=z+s*(width/2-.34)
                m['wood'].add_cylinder(x,-7,q,.39,.39,13,10)
                b('red',x,5.99,q,.83,.68,.94)
                b('red',x,7.77,q,.135,1.29,.14)
                if i:
                    prev=xs[i-1]
                    brace('red',(prev,5.25,q),(x,1.36,q),.146)
                    brace('red',(prev,1.36,q),(x,5.25,q),.146)
                    for y in (5.68,6.49,7.7,8.31):
                        b('light' if y>7 else 'red',(prev+x)/2,y,q,x-prev,.14,.19)
                    for j in range(4):
                        p=prev+(x-prev)*j/4
                        brace('red',(p,5.68,q),(p+(x-prev)/4,6.48,q),.096)
                        brace('red',(p,6.48,q),(p+(x-prev)/4,5.68,q),.096)
                        b('light',p,7.76,q,.068,1.1,.066)
                    if i%2==1:
                        b('led',x,8.57,q,.32,.23,.32)
            b('red',x,6.62,z,.61,.46,width+.2)
    trestle(-48,108,23.,10.)
    trestle(-19,108,-20.,7.)
    trestle(-23,36,0,34)
    trestle(-76,-48,15,28)
    # Partial steel truss, first section only. No extrapolation over water.
    for x in [-17,17]:
        b('base',x,8.93,0,6,7.1,27)
        b('stone',x,13.19,0,8.1,1.9,33.)
    for y in (14.35,24.79):
        b('metal',.0,y,0,42,.72,33.8)
        for j in range(17):
            b('light',0,y-.53,-16+2*j,42,.54,.23)
    for s in (-1,1):
        z=s*16.74
        for j in range(6):
            x=-21+j*7
            brace('stone',(x,14.39 if j%2 else 24.84,z),(x+7,24.84 if j%2 else 14.39,z),.71)
        for j in range(23):
            b('red',-21+j*42/22,25.8,z,.112,1.31,.112)
        for y in (25.7,26.39):
            b('red',0,y,z,42,.078,.095)
    # Orange lattice gantry. Two splayed legs over side rails and a trolley.
    for k in (-1,1):
        z=18.15*k
        b('dark',0,7.66,z,58,.52,.55)
        for i in (-1,1):
            b('red',i*10,8.28,z,4,1,.98)
            brace('red',(i*10,8.56,z),(i*2.4,40.4,z),.68)
            brace('red',(i*10,8.56,z),(i*2.4,40.4,z-2*k),.45)
        for y in range(12,40,4):
            half=10-(y-9)*.238
            b('red',0,y,z,half*2,.23,.21)
            brace('red',(-half,y,z),(half-.952,y+4,z),.21)
    for x in (-2.4,2.4):
        for y in (40.4,44.3):
            b('red',x,y,0,.58,.47,53)
        for i in range(21):
            z=-26.25+i*2.5
            brace('red',(x,40.4,z),(x,44.3,z+2.5),.215)
            brace('red',(x,44.3,z),(x,40.4,z+2.5),.215)
            b('red',x,42.27,z,.155,3.94,.185)
            b('red',0,40.4,z,5.2,.23,.19)
    b('dark',0,44.72,7,5.83,.69,6.)
    b('light',0,46.4,7,4.75,2.72,4.9)
    b('glass',0,46.44,7,4.99,1.48,5.)
    for x in (-1.7,1.7):
        for z in (6.3,7.5):
            brace('dark',(x,44.,z),(x,34.,z),.068)
    b('gold',0,33.6,6.9,3.8,1.13,1.41)
    # Nearby cofferdam and mobile crane, as seen left of the first segment.
    for x in np.linspace(-73,-51,14):
        for z in (4,26):
            b('wood',x,10.,z,.59,5.8,.45)
            b('metal',x,13.46,z,.14,1.67,.14)
    for z in (4,26):
        for y in range(8,14):
            b('wood',-62,y,z,22.86,.33,.32)
    b('red',-40,8.61,22,6,2.77,4.)
    for z in [21,23]:
        for i in range(18):
            x=-40+i*1.24
            y=10+i*1.38
            for s in (0,1.6):
                brace('red',(x,y+s,z),(x+1.24,y+s+1.38,z),.16)
            brace('red',(x,y+1.6,z),(x+1.24,y+1.38,z),.12)
            brace('red',(x,y,z),(x+1.24,y+2.98,z),.12)
            brace('red',(x,y,z),(x,y,23 if z==21 else 21),.16)
    # Concrete mixer trucks on the work deck.
    for x in [-29.,-13.,4.,22.,44.]:
        b('light',x-2.86,9.06,22,2.62,2.8,2.5)
        b('glass',x-2.98,9.66,22,2.47,1.09,2.56)
        b('red',x,7.99,22,8.66,.47,2.37)
        m['stone'].add_tube((x-1.49,9.3,22),(x+3.1,10.2,22),1.22,16)
        m['red'].add_tube((x+.11,9.62,22),(x+.55,9.71,22),1.27,16)
        for j in (-2.87,.87,2.53):
            for k in (-1,1):
                m['dark'].add_tube((x+j,7.84,22+k),(x+j,7.84,22+k*1.33),.58,10)


def hall(m,gs):
    # The eight separate OSM quadrilaterals fan out from the circulation
    # spine. Interpolate on the actual four corners, never on a bounding box.
    key=next(iter(gs))
    g=gs[key].simplify(1.)
    pts=array(g.exterior.coords[:-1])
    if len(pts)!=4:
        raise ValueError('Expected the four measured corners of an exhibition hall')
    by_z=pts[np.argsort(pts[:,1])]
    a,b=sorted(by_z[:2],key=lambda p:p[0])
    c,d=sorted(by_z[2:],key=lambda p:p[0])
    index=key-1159124179 if key>=1159124180 else 1159124184-key
    def plate(u,v):
        p=(a*(1-u)+b*u)*(1-v)+(c*(1-u)+d*u)*v
        return array(xyz(p,23.35+1.91*np.sin(np.pi*u)+.59*np.sin(np.pi*v)))
    shell(m,g,21.86,3.4,4,sill=.83)
    for p,q in edges(g):
        length=np.linalg.norm(q-p)
        t=(q-p)/length
        n=array([-t[1],t[0]])
        for k in range(6):
            y=7.84+2.27*k
            count=round(length/8.4)
            for i in range(count):
                x0=p+(q-p)*i/count+t*.042
                x1=p+(q-p)*(i+1)/count-t*.042
                mat=('light','metal','light','light','metal','light','dark')[(i*5+index+3*k)%7]
                wall(m[mat],x0,x1,y,y+2.17,.202)
            band(m['metal'],p+n*.11,q+n*.11,y-.06,.163,.37)
        band(m['light'],p,q,22.12,2.47,.84)
        band(m['cool'],p+n*.462,q+n*.462,21.04,.134,.094)
        # Service mezzanine, narrow intake blades over the entrances and
        # regular vertical joints separating the rainscreen modules.
        for k in range(6):
            band(m['dark'],p+n*.18,q+n*.18,6.34+k*.221,.11,.28)
        for j in range(count):
            pt=p+(q-p)*j/count+n*.255
            band(m['metal'],pt-t*.069,pt+t*.069,14.52,13.48,.14)
            for y in (9.46,14.01,18.54):
                s=pt+n*.014
                band(m['metal'],s,s+t*length/count*.49,y,.121,.119)
        # Loading dock frames and the segmented rolling shutters.
        count=max(1,round(length/22))
        for i in range(count):
            center=p+(q-p)*(i+.5)/count+n*.54
            x0,x1=center-t*3.91,center+t*3.91
            wall(m['metal'],x0,x1,.64,5.89)
            for x in (x0,x1):
                beam(m['dark'],xyz(x,.3),xyz(x,6.17),.41,.49)
            for y in np.arange(1.,5.9,.41):
                wall(m['dark'],x0,x1,y,y+.079,.071)
            band(m['light'],x0+n*.6,x1+n*.6,6.15,.32,1.81)
            band(m['led'],x0+n*1.27,x1+n*1.27,5.99,.116,.13)
    # Angled seams and long alternating strips of blue and silver roof
    # sheeting. Width, pitch and colour breaks are an architectural estimate.
    cols,rows=52,72
    for i in range(cols):
        def seam(j):
            v=j/rows
            return plate(i/cols+.115*np.sin(np.pi*i/cols)*(v-.5),v)
        def right(j):
            v=j/rows
            return plate((i+1)/cols+.115*np.sin(np.pi*(i+1)/cols)*(v-.5),v)
        for j in range(rows):
            p,q,t,r=seam(j),seam(j+1),right(j),right(j+1)
            edge=j/rows if index<=4 else 1-j/rows
            pat=(i*19+j*7+index*13)%41/41
            col='blue' if pat<.06+.57*edge else 'cyan' if pat<.49+.45*edge else 'light'
            m[col].add_quad(p,q,r,t)
            if j%4==0:
                beam(m['sky'] if i%8==1 else m['metal'],p,seam(j+4),.17,.177)
        if i%6==1:
            for k in (9,32,55):
                p,q=seam(k),seam(k+3)
                beam(m['light'],p+[0,.17,0],q+[0,.17,0],1.46,.31)
                beam(m['sky'],p+[0,.37,0],q+[0,.37,0],1.08,.24)
    for u,v,u1,v1 in [(0,0,0,1),(0,1,1,1),(1,1,1,0),(1,0,0,0)]:
        for a0,a1 in zip(np.linspace(0,1,25)[:-1],np.linspace(0,1,25)[1:]):
            p=plate(u+(u1-u)*a0,v+(v1-v)*a0)
            q=plate(u+(u1-u)*a1,v+(v1-v)*a1)
            m['light'].add_quad((p[0],22.,p[2]),(q[0],22.,q[2]),q,p)


def convention(m,gs):
    # Centre of the actual gap between the eight halls. The Galleria is
    # slightly bowed and flares at both entrance lobbies.
    def section(x):
        z=np.interp(x,[-330,-230,-125,-22,53,140,275,348],[-29,-21,-8,12,20,28,43,45])
        radius=np.interp(x,[-330,-245,-120,-25,50,150,266,348],[47.,42.,33.,26.,24.,28.,36.,48.])
        return z,radius
    def ridge(x,t):
        z,r=section(x)
        y=28.4+6.8*(1-abs(t))+6.65*abs(x/350)**3+2.16*np.cos(3*math.pi*t)
        return array([x,y,z+r*t])
    def span(x,k):
        return ridge(x,-1+k/12)
    xs=np.linspace(-330,348,66)
    for j,(x,y) in enumerate(zip(xs[:-1],xs[1:])):
        p,q=section(x),section(y)
        g=Polygon([(x,p[0]+p[1]),(y,q[0]+q[1]),(y,q[0]-q[1]),(x,p[0]-p[1])])
        solid(m['base'],m['stone'],g,-6,.83)
        for k in range(24):
            a,b,c,d=span(x,k),span(y,k),span(y,k+1),span(x,k+1)
            m['sky' if k in (2,3,4,7,8,15,16,19,20,21) else 'light'].add_quad(a,d,c,b)
            beam(m['metal'],a,b,.216,.218)
            beam(m['wood'],a-[0,.63,0],d-[0,.63,0],.39,.26)
            if k in (0,11,23):
                beam(m['cool'],a+[0,.17,0],b+[0,.17,0],.18,.17)
        for s in (-1,1):
            a,b=ridge(x,s),ridge(y,s)
            if s<0:
                a,b=b,a
            m['glass'].add_quad(xyz(a[[0,2]],.81),xyz(b[[0,2]],.81),b,a)
            beam(m['light'],a,b,.77,1.03)
            for k in range(4):
                c=a+(b-a)*k/4
                beam(m['metal'],xyz(c[[0,2]],.81),c,.206,.236)
            for f in (.21,.4,.57,.79):
                beam(m['metal'],a*[1,f,1],b*[1,f,1],.27,.28)
            if j%2==0:
                p=ridge(x,s*.66)
                m['light'].add_cylinder(p[0],.69,p[2],.63,.77,19.6,12)
                for t in (s*.33,s*.98):
                    beam(m['light'],p*[1,0,1]+[0,20,0],ridge(x,t),.71,.72)
    # Folded entrance glazing, an exposed bronze soffit and white portal.
    for x,s in ((-330,-1),(348,1)):
        z,r=section(x)
        for k in range(48):
            a,b=ridge(x,1-2*k/48),ridge(x,1-2*(k+1)/48)
            a[0]+=s*(1.41 if k%2==0 else -.19)
            b[0]+=s*(1.41 if k%2==1 else -.19)
            if s==-1:
                a,b=b,a
            m['glass'].add_quad(xyz(a[[0,2]],0),xyz(b[[0,2]],0),b,a)
            beam(m['light'],xyz(a[[0,2]],0),a,.23,.35)
            for f in [.22,.39,.56,.73,.90]:
                beam(m['metal'],a*[1,f,1],b*[1,f,1],.147,.177)
            a0=a.copy()
            a0[0]=x
            q=a0+array([s*17,3.,0])
            beam(m['wood'],a0,q,.38,.39)
            b0=b.copy()
            b0[0]=x
            beam(m['light'],q,b0+[s*17,3.,0],1.24,.81)
            m['light'].add_quad(a0,q,b0+[s*17,3,0],b0)
        for k in range(-2,3):
            d=z+r*.39*k
            m['light'].add_cylinder(x+s*11,0,d,.83,.92,21.,12)
            for t in (-1,1):
                beam(m['light'],(x+s*11,20,d),ridge(x,(k+t*.5)*.39)+[s*11,2.,0],.79,.88)
        m['light'].add_box(x+s*2,12.32,z,6.,.85,35.7)
        for k in (-1,1):
            m['light'].add_box(x+s*2,6.22,z+k*17.53,6.,12.43,.65)
        for k in range(-7,8):
            m['metal'].add_box(x+s*3.,2.92,z+k*1.96,.26,5.53,.155)
        m['led'].add_box(x+s*4.9,11.78,z,.094,.163,34.)


# centre, in-plane angle for drawing in local axes, base, overview distance
CENTRES={
    TRAIN:(120.28936,30.17468,8.,11.57,602),
    AIR:(120.4275,30.2375,27.25,9.91,1590),
    EXPO:(120.41416,30.27334,0.,9.99,798),
    WATER:(120.308042,30.261553,0.,2.13,302),
    BRIDGE:(120.21063,30.22526,-63.3,4.15,243),
}
IDS={TRAIN:[544319841,606762973,606762969],
     AIR:[776023304,775893373,775893371,16330394,775896972,1165474208,1168236196,1177045534],
     WATER:[486375229],BRIDGE:[],EXPO:[]}
FUNCTIONS={TRAIN:station,AIR:air,EXPO:convention,WATER:museum,BRIDGE:bridge}
HALLS={1159124179:5,1159124178:6,1159124176:8,1159124180:1,
       1159124177:7,1159124182:3,1159124181:2,1159124183:4}


def selected(entries):
    for rec in entries:
        if rec['id'] in IDS:
            yield rec,IDS[rec['id']]
        elif rec['id'].startswith('hz-mega-xiaoshan-') and int(rec['id'].split('-')[-1]) in HALLS:
            yield rec,[int(rec['id'].split('-')[-1])]


def exported(meshes,degrees,slug):
    builders=[]
    extent=height=0.
    a=math.radians(degrees)
    # glTF positions and normals are finally stored in true east/up/south.
    rotation=array([[np.cos(a),0,-np.sin(a)],[0,1,0],[np.sin(a),0,np.cos(a)]])
    for b in meshes.values():
        if not b.vertex_count:
            continue
        for layer in (b.positions,b.normals):
            for p in layer:
                p[:]=p@rotation
        data=b.build_arrays()
        pos=data['pos']
        indices=data['idx'].reshape(-1,3)
        tris=pos[indices]
        normals=np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])
        if (not np.isfinite(pos).all() or np.linalg.norm(normals,axis=1).min()<1.e-7 or
                (normals*data['nor'][indices[:,0]]).sum(axis=1).min()<-.001):
            raise ValueError((slug,b.name,'check normals or area'))
        height=max(height,pos[:,1].max())
        extent=max(extent,np.linalg.norm(pos[:,[0,2]],axis=1).max())
        builders.append(b)
    stats=write_glb(ROOT/'landmarks'/(slug+'.glb'),builders,slug)
    assert 25000<=stats['triangles'] and stats['primitives']<=16 and stats['bytes']<=8388608, stats
    print(slug,stats,round(float(height),2),flush=True)
    return stats,math.ceil(float(extent)+3),round(float(height),2)


def build(rec,ids,data,notes):
    slug=rec['id']
    x,z,angle,base,distance=CENTRES.get(slug,(rec['lon'],rec['lat'],0.,rec['baseAltM'],272))
    grid=LocalENU(x,z)
    gs={i:rotate(local_geom(data[i],grid,.24),angle,origin=(0,0)) for i in ids}
    if slug==AIR:
        # A separately mapped third-level roof is retained in the background.
        roof3=rotate(local_geom(data[1576772106],grid,.24),angle,origin=(0,0))
        gs[1168236196]=gs[1168236196].difference(roof3)
    m=palette()
    FUNCTIONS.get(slug,hall)(m,gs)
    stats,extent,h=exported(m,angle,slug)
    config=notes.get(slug,notes['hall'])
    no=HALLS[ids[0]] if slug not in IDS else None
    name=config['name'].format(n=no)
    en=config['nameEn'].format(n=no)
    sources=[*config['sources'],*['https://www.openstreetmap.org/'+
          ('relation/' if i==16330394 else 'way/')+str(i) for i in ids]]
    audit=dict(officialName=name,officialNameEn=en,
               architect=config['designer'],architecturalHeightM=h,
               structuralSystem=config['system'],keyFeaturesVerified=config['features'],
               modelAssumptions=config['notes'],referenceSources=sources,
               photoReferences=config['photos'],photoReviewDate=SURVEY,
               recentPhotoVerified=config['verified'],
               nightLighting=dict(signature=config['lights'],
                    supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],
                    emissiveMaterials=[b.name for b in m.values() if any(b.emissive) and b.vertex_count]))
    for key in ['floors','historicalPhotoReferences','unresolvedPhotoReferences','constructionStatus']:
        if key in config:
            audit[key]=config[key]
    patch=dict(name=name,nameEn=en,lon=x,lat=z,yawDeg=0,baseAltM=base,scale=1.,
               heightM=h,cutoutRadiusM=0,replacesOsmIds=list(map(str,ids)),
               description=config['description'].format(n=no),descriptionEn=config['english'].format(n=no),
               generator='pipeline/build_xiaoshan_hubs_2027.py',extentRadiusM=extent,
               focusDistanceM=distance,focusPitchDeg=config['pitch'],focusYawDeg=config['yaw'],
               stats=stats,audit=audit)
    if no:
        audit.update(sourceFootprint='way/'+str(ids[0]),hallNumber=no)
    return patch


def save_dossier(rec):
    """Refresh just this building without disturbing other region authors."""
    path=ROOT/'building'/(rec['id']+'.json')
    doc=read(path)
    info=inspect_glb_provenance(ROOT/rec['file'])
    status=quality_status(rec,rec['audit'],info['triangles'],date.fromisoformat(SURVEY))
    doc.update(name=rec['name'],nameEn=rec['nameEn'],qualityStatus=status,
               tier='LoD3-Hero' if status=='verified-recent' else 'LoD3-Unverified',
               architecturalAudit=rec['audit'])
    doc['location'].update({key:rec[key] for key in
        ('lon','lat','yawDeg','baseAltM','replacesOsmIds','cutoutRadiusM')})
    doc['provenance']['generator']=rec['generator']
    if doc['modelArtifact'].get('sha256')!=info['sha256']:
        doc['provenance']['verifiedAt']=datetime.now(timezone.utc).isoformat()
    doc['modelArtifact'].update(info)
    put(path,doc)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only',nargs='+')
    parser.add_argument('--exclude-airport',action='store_true', help='Preserve the later independently reviewed Xiaoshan airport model')
    args=parser.parse_args()
    with zipfile.ZipFile(RAW/'osm.zip') as z:
        data={f['properties']['osm_id']:sh.geometry.shape(f['geometry'])
              for f in json.loads(z.read('xiaoshan/building.geojson'))['features']}
    notes=read(NOTES)
    records=list(selected(read(REGISTRY)['landmarks']))
    assert len(records)==13
    updates=[]
    for r,ids in records:
        if args.exclude_airport and r['id'] == 'xiaoshan-intl-airport':
            continue
        if args.only and r['id'] not in args.only:
            continue
        r.update(build(r,ids,data,notes))
        if r['id']==BRIDGE:
            r['countsTowardBuildingCoverage']=False
        save_dossier(r)
        updates.append(r)
    out=RAW/'hubs-2027'
    out.mkdir(exist_ok=True)
    put(out/('registry-partial-patch.json' if args.only else 'registry-final-patch.json'),
        dict(landmarks=updates,removeIds=[]))


if __name__=='__main__':
    main()
