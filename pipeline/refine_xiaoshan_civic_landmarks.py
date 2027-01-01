#!/usr/bin/env python3
"""Rebuild Xiaoshan's mismatched civic/cultural landmark shells from documented site plans.

Source photographs are reference-only. Estimated dimensions are explicitly listed
in the building audit; the site rings are distilled from the region's OSM extract.
No registry mutation is performed here.
"""
from pathlib import Path
import argparse
import json
import math
import zipfile
import numpy as np
from shapely.geometry import shape, Polygon
from shapely.affinity import scale, translate
from shapely import orient_polygons, union_all
from build_region import LocalENU
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_ferry_landmarks import local_geom, edges, solid, roof, xyz, wall
from build_san_francisco_salesforce_core import beam
from build_sf_golden_gate_south import quad, plain, material

ROOT = Path(__file__).resolve().parents[1]
REGION = ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'
RAW = ROOT/'raw-sources/hangzhou/xiaoshan'
GEOMETRY = REGION/'building/references/civic-landmark-geometry.json'
SOURCE_IDS = {
    'xiaoshan-civic-center': [601301584,601301578,601301580,601301582,601301583],
    'kuahuqiao-canoe-museum': [1022141178,154508907],
    'wenyuan-academy-hall': [604675383,604675384,604675385],
    'xiaoshan-grand-theatre': [1002484854,1002484855,1002484856],
    'xianghu-yuewang-pavilions': [1110789830],
    'guali-cultural-sports-center': [601299496,601299497],
    'xianghu-water-gate': [],
    'hangzhou-paradise-wheel': [],
}
MAT = 'mat_concrete_architectural'
STONE = 'mat_stone_travertine_warm'
GLASS = 'mat_glass_clear_structural'

def preparation():
    entries = {e['id']: e for e in json.loads((REGION/'landmarks/registry.json').read_text())['landmarks']}
    with zipfile.ZipFile(RAW/'osm.zip') as archive:
        features=json.loads(archive.read('xiaoshan/building.geojson'))['features']
    by_id={f['properties']['osm_id']:f for f in features}
    result={}
    for slug, ids in SOURCE_IDS.items():
        e=entries[slug]
        enu=LocalENU(e['lon'],e['lat'])
        p={}
        for uid in ids:
            g=local_geom(shape(by_id[uid]['geometry']),enu,0.05)
            p[str(uid)]={'type':'Polygon','coordinates':[[[round(float(a),3),round(float(b),3)] for a,b in r.coords] for r in (g.exterior,*g.interiors)]}
        result[slug]={'lon':e['lon'],'lat':e['lat'],'baseAltM':e['baseAltM'],'footprints':p}
    result['hangzhou-paradise-wheel'].update(lon=120.2394991,lat=30.1646359,baseAltM=2.43,sourceId='node/8678678995')
    result['xianghu-water-gate'].update(baseAltM=4.65,sourceId='way/154443344')
    GEOMETRY.parent.mkdir(exist_ok=True,parents=True)
    GEOMETRY.write_text(json.dumps({'source':'OpenStreetMap regional building extract (ODbL); positions retained in EPSG:4326 and shape expressed in ENU XZ metres', 'landmarks':result},ensure_ascii=False,indent=2)+'\n')

def white(rgb=(.78,.77,.73)):
    return material(MAT,rgb)
def glass(rgb=(.20,.27,.29)):
    return material(GLASS,rgb,emissive=(.035,.04,.045))
def dark():
    # Use the shared metal ORM without multiplying its calibrated values;
    # the dark tint preserves the photographed charcoal frames.
    return material('mat_metal_anodized_silver',(.15,.16,.17))
def ring(g):
    return np.asarray(orient_polygons(g,exterior_cw=True).exterior.coords)[:-1]
def poly_at(g, factor):
    return scale(g,xfact=factor,yfact=factor,origin='centroid')
def v(p,y):
    return np.array([p[0],y,p[1]])
def place_box(mesh,p,y,w,h,d,yaw=0):
    mesh.add_box(float(p[0]),y,float(p[1]),w,h,d,yaw=yaw,cap_bottom=True)
def rectangle(g):
    pts=ring(g.minimum_rotated_rectangle)
    side=pts[1]-pts[0]; other=pts[2]-pts[1]
    if np.linalg.norm(side)<np.linalg.norm(other): side,other=other,side
    c=np.array(g.centroid.coords[0]); return c,side/np.linalg.norm(side),other/np.linalg.norm(other),np.linalg.norm(side),np.linalg.norm(other)
def slab(mesh,g,y,h=.25):
    solid(mesh,mesh,g,y-h,y)

def windows(wallmat,glassmat,metal,g,height,spacing=3.2,step=3.8,base=0.5):
    # Recess the glazing between floor spandrels and discrete structural piers.
    for a,b in edges(g):
        d=b-a;length=float(np.linalg.norm(d))
        if length<.2:continue
        u=d/length;n=np.array([-u[1],u[0]])
        count=max(1,round(length/spacing)); width=length/count
        for i in range(count):
            p=a+u*width*i; q=p+u*width
            for y in np.arange(base,height-step+.01,step):
                # glazing sits behind each facade pier/spandrel by 20cm.
                wall(glassmat,p+u*.32-n*.22,q-u*.32-n*.22,y+.42,y+step-.65)
                wall(wallmat,p,p+u*.32,y,y+step)
                wall(wallmat,q-u*.32,q,y,y+step)
                wall(wallmat,p+u*.32,q-u*.32,y,y+.42)
                wall(wallmat,p+u*.32,q-u*.32,y+step-.65,y+step)
                quad(metal,v(p+u*.32,y+.42),v(p+u*.32-n*.22,y+.42),v(p+u*.32-n*.22,y+step-.65),v(p+u*.32,y+step-.65))
                quad(metal,v(q-u*.32-n*.22,y+.42),v(q-u*.32,y+.42),v(q-u*.32,y+step-.65),v(q-u*.32-n*.22,y+step-.65))
        top=base+math.floor((height-base)/step)*step
        wall(wallmat,a,b,top,height)
        wall(wallmat,a,b,-2,base)

def triangle(mesh,a,b,c):
    pos=np.asarray([a,b,c]); mesh.add_mesh(pos,np.array([0,1,2]),uv=np.asarray([[0,0],[1,0],[.5,1]]))

def roof_hip(mesh,c,u,w,length,width,y0,rise,overhang=.5):
    # Low roof planes with broad extended eaves, common to the documented campus.
    l=length/2+overhang; d=width/2+overhang
    rr=max(0,l-d*.8)
    corners=[c-u*l-w*d,c+u*l-w*d,c+u*l+w*d,c-u*l+w*d]
    top=[c-u*rr,c+u*rr,c+u*rr,c-u*rr]
    for i in range(4):
        j=(i+1)%4
        if np.linalg.norm(top[i]-top[j])<.02:
            triangle(mesh,v(corners[i],y0),v(corners[j],y0),v(top[i],y0+rise))
        else: quad(mesh,v(corners[i],y0),v(corners[j],y0),v(top[j],y0+rise),v(top[i],y0+rise))

def build_museum(p):
    g=p['1022141178']; h=p['154508907']; c=np.array(g.centroid.coords[0])
    copper=material('mat_metal_champagne_bronze',(.30,.23,.16),metallic=.52,roughness=.66)
    seams=material('mat_metal_champagne_bronze',(.155,.115,.085))
    panel=white((.46,.43,.38)); gl=glass((.13,.19,.19)); concrete=white((.59,.58,.50))
    # The broad upper copper hull follows the mapped building roof perimeter;
    # the narrow glazed undercroft exposes its overhanging sides.
    upper=ring(g); lower=c+(upper-c)*.83
    for i,(a,b) in enumerate(zip(upper,np.roll(upper,-1,axis=0))):
        aa,bb=lower[i],lower[(i+1)%len(lower)]
        # Long horizontal joints on the patinated rectangular copper cladding.
        levels=14
        for k in range(levels):
            t0=k/levels; t1=(k+1)/levels
            q0=aa+(a-aa)*t0; q1=bb+(b-bb)*t0
            q2=bb+(b-bb)*t1; q3=aa+(a-aa)*t1
            quad(copper,v(q0,3+11*t0),v(q1,3+11*t0),v(q2,3+11*t1),v(q3,3+11*t1))
            beam(seams,v(q0,3+11*t0+.018),v(q1,3+11*t0+.018),.025,.025)
            if np.linalg.norm(q1-q0)>2.5:
                count=max(1,math.ceil(np.linalg.norm(q1-q0)/4))
                for j in range(1,count):
                    s=(j+(.35 if k%2 else -.25))/count
                    beam(seams,v(q0+(q1-q0)*s,3+11*t0),v(q3+(q2-q3)*s,3+11*t1),.02,.018)
        quad(panel,v(aa,3),v(bb,3),v(b,3),v(a,3))
    roof(copper,g,14)
    plinth=poly_at(g,.80)
    solid(panel,panel,plinth,-2,0.35)
    for a,b in edges(poly_at(g,.75)):
        wall(gl,a,b,.35,3.)
        d=b-a; L=np.linalg.norm(d)
        for s in np.linspace(.06,.94,max(2,round(L/7))):
            q=a+d*s;place_box(concrete,q,1.65,.65,2.6,.6)
    # Original-site exhibition hall is low and elliptic, with most volume below water.
    hc=np.array(h.centroid.coords[0]); outline=ring(h)
    solid(concrete,concrete,h,-2.5,.65)
    for k in range(8):
        t0=k/8; t1=(k+1)/8
        for i in range(len(outline)):
            j=(i+1)%len(outline);a=outline[i];b=outline[j]
            s0=math.cos(t0*math.pi/2)*.98+.001;s1=math.cos(t1*math.pi/2)*.98+.001
            quad(copper,v(hc+(a-hc)*s0,.65+2.0*math.sin(t0*math.pi/2)),v(hc+(b-hc)*s0,.65+2.*math.sin(t0*math.pi/2)),v(hc+(b-hc)*s1,.65+2.*math.sin(t1*math.pi/2)),v(hc+(a-hc)*s1,.65+2.*math.sin(t1*math.pi/2)))
    roof(copper,poly_at(h,.001),2.65)
    return [copper,seams,panel,gl,concrete]

def build_school(p):
    g=union_all([p['604675383'],p['604675384']]); stone=white(); glazing=glass(); steel=dark(); tile=material('mat_roof_clay_tile_jiangnan',(.22,.23,.24))
    timber=material('mat_wood_timber_traditional',(.32,.20,.13)); base=white((.61,.59,.55))
    windows(stone,glazing,steel,g,18.8,3.3,4.2)
    # Dark continuous eaves, pitched roof bands and internal courts.
    solid(steel,tile,g,17.25,18.7)
    expanded=g.buffer(.9,join_style=2)
    slab(tile,expanded,19.0,.45)
    for a,b in edges(g):
        d=b-a;L=np.linalg.norm(d);u=d/L;n=np.array([-u[1],u[0]])
        if L<3:continue
        a0=a+n*1;b0=b+n*1;a1=a-n*3.8;b1=b-n*3.8
        quad(tile,v(a0,18.8),v(b0,18.8),v(b1,21.1),v(a1,21.1))
    # Flared, charcoal Chinese-style roof, raised stair/terrace and timber screens
    # in the central forecourt, approximated from the campus photograph.
    c,u,n,library_length,library_width=rectangle(p['604675385']);
    if u[0]<0:u=-u
    if n[1]<0:n=-n
    def rect(center,l,w):
        return Polygon([center-u*l/2-n*w/2,center+u*l/2-n*w/2,center+u*l/2+n*w/2,center-u*l/2+n*w/2])
    platform=p['604675385']; solid(base,base,platform,-2,3.5)
    for i in range(12):
        q=c+n*(library_width/2+i*.65);place_box(base,q,3.4-i*.275,15,.4,.70,math.atan2(u[1],u[0]))
    inner=rect(c,library_length*.86,library_width*.69)
    solid(timber,tile,inner,3.5,11.8)
    for a,b in edges(inner):
        d=b-a; L=np.linalg.norm(d)
        for t in np.linspace(.04,.96,max(4,round(L/4))):
            q=a+d*t;place_box(timber,q,7.5,.45,8,.45)
        wall(glazing,a,b,4.7,7.1,off=-.04)
        wall(glazing,a,b,8.2,10.9,off=-.04)
    slab(tile,rect(c,library_length*.93,library_width*.85),7.8,.55)
    roof_hip(tile,c,u,n,library_length*.86,library_width*.69,11.7,3.2,1.8)
    for q in [np.array([-97.,-4.]),np.array([112.,-5.])]:
        tower=rect(q,15.,14.)
        solid(stone,stone,tower,18.7,25.2)
        solid(glazing,tile,tower,25.2,26.4)
        roof_hip(tile,q,u,n,16,15,26.4,2.3,1.3)
    return [stone,glazing,steel,tile,timber,base]

def build_guali(p):
    main=p['601299496']; annex=p['601299497']
    concrete=white((.65,.67,.67)); white_metal=material('mat_metal_anodized_silver',(.77,.79,.80),metallic=.38,roughness=.45)
    gray_metal=material('mat_metal_anodized_silver',(.50,.53,.55),metallic=.38,roughness=.45)
    glazing=glass((.23,.32,.37)); dark_metal=dark()
    # Primary arena is an elliptic silvery ring over an oval floor.
    center=np.array(main.centroid.coords[0]); q=ring(main); angles=np.arange(72)*2*math.pi/72
    _,u,n,l,w=rectangle(main)
    if u[0]*n[1]-u[1]*n[0]>0:n=-n
    def at(theta,radius,y):
        return v(center+u*math.cos(theta)*l/2*radius+n*math.sin(theta)*w/2*radius,y)
    solid(concrete,concrete,main,-2,2.7)
    for i in range(72):
        a=angles[i];b=angles[(i+1)%72]
        quad(glazing,at(a,.90,2.7),at(b,.90,2.7),at(b,.92,17.5),at(a,.92,17.5))
        beam(dark_metal,at(a,.92,2.7),at(a,.92,17.5),.18)
    # Diamond-like interlocking panels across the sloping shell, using real
    # depth, individual seams and a raised glazed central oculus cap.
    levels=[(.91,3.2),(.97,7),(.995,13.4),(.96,19.9),(.86,25.),(.65,28.0),(.43,26.0),(.24,24.3)]
    for k in range(len(levels)-1):
        r0,y0=levels[k];r1,y1=levels[k+1]
        for i in range(72):
            a=angles[i];b=a+2*math.pi/72
            p0=at(a+(k%2)*math.pi/72,r0,y0);p1=at(b+(k%2)*math.pi/72,r0,y0)
            p2=at(b+((k+1)%2)*math.pi/72,r1,y1);p3=at(a+((k+1)%2)*math.pi/72,r1,y1)
            mid=(p0+p1+p2+p3)/4;mid[1]+=.20
            ma=white_metal if (i+k)%5 else gray_metal
            for a1,b1 in [(p0,p1),(p1,p2),(p2,p3),(p3,p0)]:
                triangle(ma,a1,b1,mid)
            beam(gray_metal,p0,p3,.035);beam(gray_metal,p0,p1,.035)
    central=poly_at(main,.24); roof(glazing,central,24.3)
    solid(concrete,concrete,annex,-2,2.7)
    solid(glazing,concrete,annex,2.7,20.)
    # Distinct rectangular training hall: triangulated exterior metal lattice
    # plus a series of actual three-dimensional triangular skylight ridges.
    for a,b in edges(annex):
        d=b-a;L=np.linalg.norm(d);u2=d/L;n2=np.array([-u2[1],u2[0]])
        steps=max(3,round(L/6.8));step=L/steps
        for row in range(4):
            low=2.7+row*4.15;high=low+4.15
            for i in range(steps):
                q0=a+u2*i*step+n2*.18;q1=q0+u2*step;qmid=(q0+q1)/2
                if row%2==0:
                    beam(white_metal,v(q0,low),v(qmid,high),.52)
                    beam(white_metal,v(q1,low),v(qmid,high),.52)
                else:
                    beam(white_metal,v(q0,high),v(qmid,low),.52)
                    beam(white_metal,v(q1,high),v(qmid,low),.52)
                beam(white_metal,v(q0,high),v(q1,high),.25)
    c,u,n,l,w=rectangle(annex); count=11
    for i in range(count):
        a=c+u*(-l/2+i*l/count);b=c+u*(-l/2+(i+1)*l/count);q=(a+b)/2
        for sign in [-1,1]:
            quad(glazing,v(a+n*w/2*sign,20.),v(b+n*w/2*sign,20.),v(b+n*w/2*sign,20.05),v(a+n*w/2*sign,20.05))
        for a0 in [a,b]:
            quad(glazing,v(a0-n*w/2,20.),v(a0+n*w/2,20.),v(q+n*w/2,22.2),v(q-n*w/2,22.2))
            beam(dark_metal,v(a0-n*w/2,20.),v(q-n*w/2,22.2),.18)
            beam(dark_metal,v(a0+n*w/2,20.),v(q+n*w/2,22.2),.18)
    return [concrete,white_metal,gray_metal,glazing,dark_metal]

def build_bridge(_):
    stone=material(STONE,(.66,.63,.55)); dark_stone=material(STONE,(.48,.44,.37)); road=plain('bridge-stone-roadway',(.31,.30,.27)); rail=white((.65,.62,.55))
    # Existing mapped roadway between endpoints (-40,-38), (40,38).
    u=np.array([80.,76.]);u/=np.linalg.norm(u); n=np.array([-u[1],u[0]])
    def q(s,y,d): return v(u*s+n*d,y)
    def bridge(length,width,spans,s0,d0,high):
        # Five semicircular openings on the traffic bridge; one masonry arch on old bridge.
        pier=2.;step=length/spans;r=(step-pier)/2.;deck_center=high
        def deck(s):return deck_center-(.00007 if spans>1 else .021)*(s-s0)**2
        for i in range(spans):
            c=s0-length/2+(i+.5)*step
            left=c-step/2;right=c+step/2
            for j in range(28):
                a=left+(right-left)*j/28;b=left+(right-left)*(j+1)/28
                def intr(s):return -3.+math.sqrt(max(0,r*r-(s-c)**2))*.79 if abs(s-c)<r else -3.
                ya,yb=intr(a),intr(b)
                for d in [d0-width/2,d0+width/2]:
                    if d>d0: quad(stone,q(a,ya,d),q(b,yb,d),q(b,deck(b),d),q(a,deck(a),d))
                    else: quad(stone,q(a,deck(a),d),q(b,deck(b),d),q(b,yb,d),q(a,ya,d))
                quad(dark_stone,q(a,ya,d0-width/2),q(a,ya,d0+width/2),q(b,yb,d0+width/2),q(b,yb,d0-width/2))
                quad(road,q(a,deck(a),d0+width/2),q(b,deck(b),d0+width/2),q(b,deck(b),d0-width/2),q(a,deck(a),d0-width/2))
                # voussoir joints follow the true arch reveal.
                for d in [d0-width/2-.035,d0+width/2+.035]:
                    beam(dark_stone,q(a,ya,d),q(b,yb,d),.08)
            for d in [d0-width/2-.12,d0+width/2+.12]:
                for s in np.linspace(left,right,8,endpoint=False):
                    beam(rail,q(s,deck(s),d),q(s,deck(s)+.92,d),.19)
                    t=s+(right-left)/8
                    beam(rail,q(s,deck(s)+.78,d),q(t,deck(t)+.78,d),.12)
        for end in [s0-length/2,s0+length/2]:
            c=u*end+n*d0;place_box(stone,c,-1.,2.8,4.5,width)
    # Road surface 91 m documented, 7m wide; additional approach segments
    # already supplied by the OSM roadway compiler.
    bridge(90.9,7.,5,0.,0.,6.85)
    # Old single-span bridge close to northwest shore on the lake-side bank.
    bridge(15.5,3.5,1,-31.,12.,4.0)
    return [stone,dark_stone,road,rail]

def build_wheel(_):
    white_metal=material('mat_metal_anodized_silver',(.82,.84,.85),metallic=.35)
    dark_metal=dark();gl=glass((.40,.58,.64));shell=plain('cabin-white-painted-aluminium',(.88,.86,.81),metallic=.28,roughness=.48)
    accent=plain('wheel-hub-painted-red',(.62,.14,.12),metallic=.18);concrete=white((.56,.54,.51))
    # Manufacturer: 49 m highest, 26.5 m axis, diameter 45 m, 32 gondolas.
    for sign in [-1,1]:
        for x in [-9.2,-4.5,4.5,9.2]:
            place_box(concrete,np.array([x,sign*8]),-.95,2.4,2.7,2.4)
            beam(white_metal,(x,.35,sign*8),(x*.13,26.5,sign*1.8),.68)
    beam(dark_metal,(0,26.5,-2.7),(0,26.5,2.7),1.05)
    def p(t,r=22.5,z=0):return np.array([r*math.cos(t),26.5+r*math.sin(t),z])
    for i in range(96):
        a=2*math.pi*i/96;b=2*math.pi*(i+1)/96
        for z in [-.62,.62]:
            beam(white_metal,p(a,z=z),p(b,z=z),.24)
        beam(white_metal,p(a,z=-.62),p(a,z=.62),.17)
        beam(white_metal,p(a,z=-.62),p(b,z=.62),.13)
    for i in range(32):
        a=i*2*math.pi/32
        px,py,pz=p(a)
        for z in [-.62,.62]:
            beam(white_metal,(0,26.5,z*2),p(a,z=z),.09)
        beam(dark_metal,(px,py,0),(px,py-1.0,0),.16)
        place_box(shell,np.array([px,0]),py-1.1,1.7,.17,1.65)
        place_box(shell,np.array([px,0]),py-2.78,1.85,.28,1.72)
        place_box(gl,np.array([px,0]),py-1.94,1.66,1.45,1.53)
        for x in [-.85,.85]:
            for z in [-.77,.77]:beam(shell,(px+x,py-2.66,z),(px+x,py-1.1,z),.07)
    place_box(accent,np.array([0,0]),26.5,1.5,1.5,3.2)
    place_box(concrete,np.array([0,-3.1]),.2,10.,.4,6.2)
    return [white_metal,dark_metal,gl,shell,accent,concrete]

def build_civic(p):
    g=p['601301584']; stone=white((.81,.79,.73)); glazing=glass((.22,.42,.41)); metal=dark(); roofmat=white((.69,.68,.65))
    # The design office's People’s Square photograph shows a squat lobed
    # four-storey central hall with white horizontal spandrels and green glass,
    # and pale rectangular wings with flat projecting crowns behind it.
    solid(stone,stone,g,-2.,.3)
    for a,b in edges(g):
        for y in [0.3,3.5,6.7,9.9]:
            wall(glazing,a,b,y+.75,y+2.7)
            wall(stone,a,b,y,y+.75)
            wall(stone,a,b,y+2.7,y+3.2)
            d=b-a;L=np.linalg.norm(d)
            for t in np.linspace(.04,.96,max(2,round(L/2.3))):
                q=a+d*t;place_box(metal,q,y+1.72,.085,1.96,.085)
    slab(roofmat,g.buffer(.35,join_style=2),13.4,.45)
    c=np.array(g.centroid.coords[0]); dome=glass((.26,.48,.44))
    for k in range(9):
        a=k*math.pi/18;b=(k+1)*math.pi/18
        for i in range(60):
            t=i*math.pi/30;s=(i+1)*math.pi/30
            def d(vv,aa):return (c[0]+22*math.cos(aa)*math.cos(vv),13.4+3.8*math.sin(aa),c[1]+20*math.cos(aa)*math.sin(vv))
            if k==8: triangle(dome,d(t,b),d(s,a),d(t,a))
            else: quad(dome,d(t,b),d(s,b),d(s,a),d(t,a))
    for uid in ['601301578','601301580','601301582','601301583']:
        h=p[uid]
        windows(stone,glazing,metal,h,18.1,3.5,3.5,.6)
        slab(roofmat,h.buffer(.35,join_style=2),18.6,.55)
        cc,u,n,l,w=rectangle(h); yaw=math.atan2(u[1],u[0])
        place_box(stone,cc,19.4,l*.64,2.1,w*.64,yaw)
        place_box(roofmat,cc,20.8,l*.77,.6,w*.77,yaw)
    return [stone,glazing,metal,roofmat,dome]

def build_theatre(p):
    cultural=union_all([p['1002484854'],p['1002484855']]);theatre=p['1002484856']
    stone=white((.74,.74,.71));roofmat=material('mat_metal_anodized_silver',(.55,.57,.58),metallic=.24,roughness=.55)
    glazing=glass((.21,.37,.40));concrete=white((.63,.61,.56)); steel=dark()
    # Site plan shows an independent theatre 84m E-W by 63m N-S.
    c,u,n,l,w=rectangle(theatre)
    if u[0]<0:u=-u
    if u[0]*n[1]-u[1]*n[0]<0:n=-n
    def point(t,j,y):return v(c+u*t*l/2+n*j*w/2,y)
    def profile(t):return 19.2+3.7*math.sin((t+.04)*math.pi)-1.0*t+6.5*max(0.,(-t-.67)/.33)**2
    base=poly_at(theatre,.94)
    windows(stone,glazing,steel,base,14.6,4.1,4.5,1.)
    slab(concrete,theatre,1.0,.65)
    # Actual roof is a continuous curved wave, rising over the front canopy
    # and auditorium. The higher rear fly tower has its own sweeping cap.
    ts=np.linspace(-1.03,1.03,68)
    for a,b in zip(ts[:-1],ts[1:]):
        y0,y1=profile(a),profile(b)
        quad(roofmat,point(a,1.04,y0),point(b,1.04,y1),point(b,-1.04,y1),point(a,-1.04,y0))
        quad(roofmat,point(a,-1.04,y0-.38),point(b,-1.04,y1-.38),point(b,1.04,y1-.38),point(a,1.04,y0-.38))
        for j in [-1.,1.]:
            quad(stone,point(a,j,14.6),point(b,j,14.6),point(b,j,y1-.39),point(a,j,y0-.39)) if j==1. else quad(stone,point(b,j,14.6),point(a,j,14.6),point(a,j,y0-.39),point(b,j,y1-.39))
            beam(roofmat,point(a,j*1.04,y0-.35),point(b,j*1.04,y1-.35),.40)
    quad(glazing,point(-.94,1.,1.),point(-.94,-1.,1.),point(-.94,-1.,14.5),point(-.94,1.,14.5))
    for j in np.linspace(-.84,.84,9):
        beam(stone,point(-.92,j,13.0),point(-1.,j,profile(-1.)-.5),.35)
        beam(stone,point(-.965,j,1.),point(-.965,j,14.3),.44)
    # Shallow stepped entrance directly to the western square.
    for i in range(14):
        q=c+u*(-l/2-i*.46);place_box(concrete,q,2.0-i*.14,.48,.26,w*.86,math.atan2(u[1],u[0]))
    # Three independent curved eyebrow canopies shelter the long glazed bays.
    for j in [-1.,1.]:
        for t in [-.44,.02,.48]:
            for a,b in zip(np.linspace(t-.17,t+.17,13)[:-1],np.linspace(t-.17,t+.17,13)[1:]):
                ya=13.7+2.4*math.sin(math.pi*(a-t+.17)/.34);yb=13.7+2.4*math.sin(math.pi*(b-t+.17)/.34)
                quad(roofmat,point(a,j*.97,ya),point(b,j*.97,yb),point(b,j*1.065,yb),point(a,j*1.065,ya))
    rear=Polygon([c+u*l*.32-n*w*.34,c+u*l*.46-n*w*.34,c+u*l*.46+n*w*.34,c+u*l*.32+n*w*.34])
    solid(stone,roofmat,rear,14.5,24.7)
    cc=np.array(rear.centroid.coords[0]);place_box(roofmat,cc,25.2,l*.17,.55,w*.75,math.atan2(u[1],u[0]))
    # Separate library/cultural building; height and glazing subdivisions are estimates.
    windows(stone,glazing,steel,cultural,19.0,3.5,4.)
    slab(roofmat,cultural.buffer(.6,join_style=2),19.6,.55)
    return [stone,roofmat,glazing,concrete,steel]

def build_kiln(p):
    # The mapped art gallery is one broad building. Exterior appearance has
    # not yet been independently verified, so keep its shell low and neutral.
    g=p['1110789830']; stone=white((.70,.68,.62)); glazing=glass(); roofmat=dark()
    windows(stone,glazing,roofmat,g,8.5,4.8,4.,.5)
    slab(roofmat,g.buffer(.3,join_style=2),8.9,.4)
    return [stone,glazing,roofmat]

BUILDERS={'kuahuqiao-canoe-museum':build_museum,'wenyuan-academy-hall':build_school,'guali-cultural-sports-center':build_guali,'xianghu-water-gate':build_bridge,'hangzhou-paradise-wheel':build_wheel,'xiaoshan-civic-center':build_civic,'xiaoshan-grand-theatre':build_theatre,'xianghu-yuewang-pavilions':build_kiln}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--only',nargs='+',choices=BUILDERS)
    a=parser.parse_args()
    if a.prepare: preparation()
    data=json.loads(GEOMETRY.read_text())['landmarks']
    for slug in a.only or BUILDERS:
        p={uid:shape(g) for uid,g in data[slug]['footprints'].items()}
        out=REGION/'landmarks'/f'{slug}.glb'
        m=BUILDERS[slug](p)
        stats=write_glb(out,m,scene_name=slug)
        print(slug,stats)
if __name__=='__main__':
    main()
