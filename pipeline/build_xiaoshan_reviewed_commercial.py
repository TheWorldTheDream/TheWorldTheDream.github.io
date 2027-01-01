#!/usr/bin/env python3
"""Resculpt commercial landmark exteriors using the frozen Hangzhou GIS and reviewed photos."""
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import shapely as sh
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import nearest_points
from build_region import LocalENU, RasterGrid
from build_san_francisco_ferry_landmarks import local_geom, edges, polys, roof, solid, wall, band, xyz, facade
from build_san_francisco_salesforce_core import beam
from build_san_francisco_salesforce_eight import floor_curtain
from build_sydney_circular_quay_west import materials, body, detailed_body, stone_window_frames, curtain_frames
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

REGION=REPO_ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'
RAW=REPO_ROOT/'raw-sources/hangzhou/xiaoshan'
GEN='pipeline/build_xiaoshan_reviewed_commercial.py'
PHOTOS=RAW/'review-wuchang'

def sources():
    with zipfile.ZipFile(RAW/'osm.zip') as z:
        features=json.loads(z.read('xiaoshan/building.geojson'))['features']
    return {str(f['properties']['osm_id']):f for f in features}

def geo(f):
    return sh.geometry.shape(f['geometry'])

def local(f,enu):
    return local_geom(geo(f),enu,.12)

def center(f):
    p=geo(f).centroid
    return p.x,p.y

def scale(g,f):
    return sh.orient_polygons(affinity.scale(g,f,f,origin='centroid'),exterior_cw=True)

def clamp_base(g,enu,terrain,alt):
    samples=[terrain.sample(x,y) for p in polys(g) for x,y in p.exterior.coords]
    return min(-2.8,min(samples)-alt-2.8)

def flatten(g):
    return sh.orient_polygons(g,exterior_cw=True)

def merge(shapes):
    return flatten(sh.union_all(shapes))

def rect_frame(g):
    p=np.array(g.minimum_rotated_rectangle.exterior.coords)[:-1]
    c=p.mean(axis=0)
    u=p[1]-p[0];w=np.linalg.norm(u);u/=w
    v=p[2]-p[1];d=np.linalg.norm(v);v/=d
    return c,u,v,w,d

def clipped_rect(c,u,v,w,d,r):
    points=[(-w/2+r,-d/2),(w/2-r,-d/2),(w/2,-d/2+r),(w/2,d/2-r),
            (w/2-r,d/2),(-w/2+r,d/2),(-w/2,d/2-r),(-w/2,-d/2+r)]
    p=Polygon([c+u*x+v*z for x,z in points])
    return flatten(p)

def glazed_tower(m,g,lo,hi,n,bay=2.0,vertical=.10,horizontal=.16,depth=.22,crown=2.4,detailed=True):
    roof(m['roof'],g,hi-crown)
    ys=np.linspace(lo,hi-crown,n+1)
    for k,(a,b) in enumerate(zip(ys[:-1],ys[1:])):
        floor_curtain(m,g,a,b,bay=bay,pier=vertical,spandrel=horizontal,depth=depth,wide=True,seed=k)
        if detailed:
            curtain_frames(m,g,a,b,bay,horizontal,depth,bar=vertical*.62,head=.065)
    for a,b in edges(g):
        wall(m['steel'],a,b,hi-crown,hi)
        band(m['white'],a,b,hi-.09,.18,.20)
    inset=scale(g,.94)
    roof(m['roof'],inset,hi-.30)

def low_podium(m,g,base,h,floors=4,kind='glass'):
    if g.is_empty:return
    solid(m['concrete'],m['roof'],g,base,0)
    detailed_body(m,g,0,h,floors,kind,bay=3.1,pier=.25 if kind=='glass' else .67,spandrel=.32 if kind=='glass' else .7,depth=.40,accent=True)
    roof(m['roof'],g,h)
    for a,b in edges(g):band(m['steel'],a,b,h-.12,.24,.35)

def night_rooms(m,g,y0,y1,step,bay,depth=.17):
    if 'windowLight' not in m:
        m['windowLight']=MeshBuilder('occupied_room_luminaire',base_color=(.055,.09,.13,1),emissive=(.06,.05,.03))
    for k,y in enumerate(np.arange(y0,y1-step*.6,step)):
        for a,b in edges(g):
            d=b-a;length=np.linalg.norm(d)
            if length<1:continue
            count=max(1,round(length/bay))
            for j in range(count):
                if (k*11+j*7+int(abs(a[0])*4+abs(a[1])*3))%19 not in (2,5,11):continue
                p=a+d*(j+.15)/count;q=a+d*(j+.84)/count
                wall(m['windowLight'],p,q,y+step*.22,min(y+step*.78,y1-.08),-depth+.015)

def lobby(m,g,h):
    for a,b in edges(g):
        d=b-a;ll=np.linalg.norm(d)
        if ll<.35:continue
        o=np.array([-d[1],d[0]])/ll
        wall(m['glassAccent'],a,b,0,h,-.24)
        ns=max(1,round(ll/4.8))
        for j in range(ns+1):
            p=a+d*j/ns+o*.02
            beam(m['steel'],xyz(p,0),xyz(p,h),.15,.26)
        band(m['white'],a,b,h-.20,.40,.50)

def loft_quad(mesh,a,b,c,d,y0,y1):
    mesh.add_quad(xyz(a,y0),xyz(b,y0),xyz(c,y1),xyz(d,y1))

def wangchao(m,g,base,annex):
    solid(m['concrete'],m['roof'],g,base,0.)
    c,u,v,w,d=rect_frame(g)
    def ring(t):
        # The published elevation shows two smooth bulges and narrowed
        # upper/lower meeting zones, and eight inclined perimeter columns.
        factor=np.interp(t,[0,.12,.28,.50,.66,.78,1.],[1,1.08,1.21,.94,1.02,1.06,.64])
        cut_ratio=.045+.30*(math.sin(2*math.pi*t)**2)
        p=clipped_rect(c,u,v,w*factor,d*factor,min(w,d)*factor*cut_ratio)
        return np.asarray(p.exterior.coords)[:-1]
    base_ring=ring(0);roof(m['roof'],Polygon(base_ring),0.)
    ys=np.r_[0,12.6,np.linspace(12.6,280,56)[1:]]
    last=None
    for k,(y0,y1) in enumerate(zip(ys[:-1],ys[1:])):
        a=ring(y0/280);b=ring(y1/280)
        if last is not None:
            b=np.roll(b,-min(range(8),key=lambda ii:np.linalg.norm(a[0]-b[ii])),axis=0)
        for i in range(8):
            j=(i+1)%8;p=a[i];q=a[j];r=b[j];s=b[i]
            length=(np.linalg.norm(q-p)+np.linalg.norm(r-s))/2
            count=max(1,round(length/1.8))
            for bay in range(count):
                f=bay/count;f1=(bay+1)/count
                x=p+(q-p)*f;xx=p+(q-p)*f1;z=s+(r-s)*f;zz=s+(r-s)*f1
                selected=(k*11+bay*7+i*2)%13==3
                loft_quad(m['glassAccent'] if selected else m['glass'],x,xx,zz,z,y0+.10,y1-.055)
                beam(m['steel'],xyz(x,y0+.10),xyz(z,y1-.055),.055,.105)
            band(m['steel'],p,q,y0+.13,.26,.26)
            # Eight visible structural mega-columns are the real geometric
            # boundary of the narrow/wide chamfered corner panels.
            beam(m['white'],xyz(p+(p-c)/max(1,np.linalg.norm(p-c))*.24,y0),xyz(s+(s-c)/max(1,np.linalg.norm(s-c))*.24,y1),1.65,1.42)
        last=b
    roof(m['roof'],Polygon(last),280)
    if annex is not None:
        # Published ten-storey annexe has a rounded outline and silver
        # structural edge frame, connected at lower levels to main tower.
        low_podium(m,annex,base,50,10,'glass')
        for a,b in edges(annex):
            if np.linalg.norm(b-a)>4:
                band(m['white'],a,b,49.5,.7,.50)
    return m

def boya(m,g,base,annex):
    solid(m['concrete'],m['roof'],g,base,0.)
    if annex is not None:
        low_podium(m,annex.difference(g),base,32,7,'glass')
    lobby(m,g,10.4)
    glazed_tower(m,g,10.4,223,48,bay=1.9,vertical=.09,horizontal=.20,depth=.18,crown=2.5)
    # Actual tall blue tower has a pale perimeter return at the crown,
    # with an inward-curving white frame visible on prominent faces.
    for a,b in edges(g):
        d=b-a;ll=np.linalg.norm(d)
        if ll<10:continue
        t=d/ll;o=np.array([-t[1],t[0]])
        p=a+d*.10+o*.11;q=a+d*.90+o*.11
        y0=10.4;top=218.;curve_height=26.
        beam(m['white'],xyz(p,y0),xyz(p,top-curve_height),.62,.65)
        beam(m['white'],xyz(q,y0),xyz(q,top-curve_height),.62,.65)
        for side in (0,1):
            path=[]
            for r in np.linspace(0,1,10):
                x=(p if side==0 else q)+d*(.14 if side==0 else -.14)*(r*r)
                path.append(xyz(x,top-curve_height+curve_height*r))
            for a0,b0 in zip(path[:-1],path[1:]):beam(m['white'],a0,b0,.62,.65)
        band(m['white'],p+d*.14,q-d*.14,top-.25,.50,.50)
    night_rooms(m,g,11,220,4.42,1.9)
    return m

def nuode(m,parts,base):
    p1,p2,low=(parts[i] for i in ['581869889','581869890','1020171745'])
    low_podium(m,low,base,13.5,3,'glass')
    for g,hi,n in ((p1,155.,37),(p2,110.,25)):
        solid(m['concrete'],m['roof'],g,base,0.)
        # Actual frontage is a gently undulating rounded outline with white
        # horizontal ribbons and clear dark blue reflective glazing.
        lobby(m,g,13.5)
        glazed_tower(m,g,13.5,hi,n-2,bay=1.75,vertical=.07,horizontal=.33,depth=.22,crown=3.8)
        for y in np.linspace(13.5,hi-4,n-1):
            for a,b in edges(g):band(m['white'],a,b,y+.20,.36,.45)
        night_rooms(m,g,14,hi-5,(hi-18)/(n-3),1.75)
    return m

def bodi_tower(m,g,base,hi,n,is_c=False,annex=None):
    if annex is not None and not annex.is_empty:
        low_podium(m,annex,base,12.0,3,'glass')
    solid(m['concrete'],m['roof'],g,base,0.)
    lobby(m,g,10.)
    # Rounded triangular mapped section, with sloped roof returns on the
    # tallest building and a small rounded cap on each shorter shaft.
    ys=np.linspace(10.,hi,n)
    center_pt=np.asarray(g.centroid.coords[0])
    c0,u,v,w,d=rect_frame(g)
    if w<d:u,v,w,d=v,u,d,w
    # Photos show one curved high return beside a lower sloping crown
    # edge, not a radio mast. The exact roof slope is visually estimated.
    slope=7.0 if is_c else 3.0
    def roof_y(p,y):
        projection=float(np.dot(p-c0,u)/(w*.5))
        fraction=max(0,min(1,(projection+1)*.5))
        fade=max(0,(y-(hi-24))/24)
        return y-slope*fraction*fade
    for k,(y0,y1) in enumerate(zip(ys[:-1],ys[1:])):
        def factor(y):return 1.0-max(0,(y-(hi-(32 if is_c else 15)))/(32 if is_c else 15))*(.16 if is_c else .09)
        f0=factor(y0);f1=factor(y1)
        for a,b in edges(g):
            p=center_pt+(a-center_pt)*f0;q=center_pt+(b-center_pt)*f0
            r=center_pt+(b-center_pt)*f1;s=center_pt+(a-center_pt)*f1
            ll=(np.linalg.norm(q-p)+np.linalg.norm(r-s))/2
            count=max(1,round(ll/1.8))
            for j in range(count):
                f=j/count;f2=(j+1)/count
                x=p+(q-p)*f;xx=p+(q-p)*f2;z=s+(r-s)*f;zz=s+(r-s)*f2
                panel=m['glassAccent'] if (k*11+j*7)%17==2 else m['glass']
                panel.add_quad(xyz(x,roof_y(x,y0+.12)),xyz(xx,roof_y(xx,y0+.12)),
                               xyz(zz,roof_y(zz,y1-.04)),xyz(z,roof_y(z,y1-.04)))
                beam(m['steel'],xyz(x,roof_y(x,y0+.10)),xyz(z,roof_y(z,y1)),.065,.13)
            beam(m['steel'],xyz(p,roof_y(p,y0+.12)),xyz(q,roof_y(q,y0+.12)),.19,.23)
        if k==len(ys)-2:
            cap=scale(g,f1)
            for tri in sh.constrained_delaunay_triangles(cap).geoms:
                x=np.array(tri.exterior.coords[:-1])
                if x.shape!=(3,2):continue
                vertices=np.array([xyz(p,roof_y(p,hi)) for p in x])
                normal=np.cross(vertices[1]-vertices[0],vertices[2]-vertices[0])
                if np.linalg.norm(normal)<1e-7:continue
                if normal[1]<0:vertices=vertices[::-1];normal=-normal
                normal/=np.linalg.norm(normal)
                m['roof'].add_mesh(vertices,np.array([0,1,2]),nor=np.tile(normal,(3,1)),uv=x/4)
            for a,b in edges(cap):
                beam(m['white'],xyz(a,roof_y(a,hi-.25)),xyz(b,roof_y(b,hi-.25)),.40,.31)
            # Architectural height from CVU, even where the highest visible
            # crown point is slightly inward from the base outline.
            a=min(np.asarray(cap.exterior.coords[:-1]),key=lambda x:np.dot(x-c0,u))
            m['white'].add_box(a[0],hi-.10,a[1],.35,.20,.35)
    # Silver vertical border features from the actual rounded, elongated
    # facades. Their upper ends follow the crest taper, never add spires.
    for a,b in edges(g.simplify(.6)):
        d=b-a;ll=np.linalg.norm(d)
        if ll<7:continue
        p=a+d*.10
        for y0,y1 in zip(ys[:-1],ys[1:]):
            p0=center_pt+(p-center_pt)*factor(y0);p1=center_pt+(p-center_pt)*factor(y1)
            beam(m['white'],xyz(p0,roof_y(p0,y0)),xyz(p1,roof_y(p1,y1)),.23,.30)
    return m

def aoti(m,parts,base):
    # The handover notices specify 160m riverside and 200m landward. Actual
    # OSM shoreline distances identify the western part as riverside.
    for key,hi,n in [('920617149',160.,33),('920617148',200.,43)]:
        g=parts[key]
        solid(m['concrete'],m['roof'],g,base,0.)
        lobby(m,g,9.)
        glazed_tower(m,g,9.,hi,n-2,bay=1.85,vertical=.12,horizontal=.22,depth=.21,crown=4.4)
        for a,b in edges(g):
            d=b-a;ll=np.linalg.norm(d)
            if ll<5:continue
            o=np.array([-d[1],d[0]])/ll
            count=max(1,round(ll/2.8))
            for j in range(count):
                p=a+d*j/count+o*.08
                beam(m['steel'],xyz(p,9),xyz(p,hi-4.4),.16,.26)
            # Photographed roof hood and corner light treatment.
            band(m['led'],a,b,hi-.22,.09,.22)
            for endpoint in (a,b):beam(m['led'],xyz(endpoint,hi*.80),xyz(endpoint,hi-.20),.055,.055)
        night_rooms(m,g,9,hi-4,(hi-13)/(n-3),1.85)
    return m

def juri(m,parts,base):
    a,b=(parts[i] for i in ('605026694','581734226'))
    for g,hi,n in ((a,150.,30),(b,100.,20)):
        solid(m['concrete'],m['roof'],g,base,0.)
        lobby(m,g,9.5)
        glazed_tower(m,g,9.5,hi,n-2,bay=2.25,vertical=.10,horizontal=.16,depth=.22,crown=2.2)
        for y in (hi*.33,hi*.66,hi*.89):
            for p,q in edges(g):wall(m['dark'],p,q,y,y+1.35,.03)
        if hi<120:
            for p,q in edges(g):
                d=q-p;ll=np.linalg.norm(d)
                if ll<1:continue
                n0=max(1,round(ll/2.65))
                for j in range(n0+1):
                    r=p+d*j/n0
                    beam(m['white'],xyz(r,9.5),xyz(r,hi-2.2),.15,.32)
        night_rooms(m,g,10,hi-3,(hi-13)/(n-2),2.25)
    # The property photo shows a shared low streetfront connector between
    # the two towers. Its extent is a conservative interpolation within
    # the gap, without replacing the separate nearby 协和辉丰 footprint.
    p,q=nearest_points(a,b);p=np.array(p.coords[0]);q=np.array(q.coords[0]);d=q-p
    if np.linalg.norm(d)>2:
        n=d/np.linalg.norm(d);o=np.array([-n[1],n[0]])*5.5
        link=flatten(Polygon([p-o,p+o,q+o,q-o]))
        low_podium(m,link.difference(merge([a,b])),base,9.0,2,'glass')
    return m

def hotel(m,g,base):
    # 544319782 is the mapped complex, not the older unrelated cluster.
    # Main shaft location is fitted to the broad northern terminal of the
    # mapped diagonal hotel outline, from the historical elevated facade.
    c,u,v,w,d=rect_frame(g)
    if w<d:u,v,w,d=v,u,d,w
    if u[1]>0:u=-u
    candidates=[]
    for t in np.linspace(-.34,.34,19):
        p=c+u*w*t
        tower=clipped_rect(p,u,v,43.,43.,.3)
        if g.buffer(1.0).covers(tower):
            candidates.append((t,tower))
    tower=max(candidates,key=lambda x:x[0])[1] if candidates else scale(g.minimum_rotated_rectangle,.28).intersection(g)
    solid(m['concrete'],m['roof'],g,base,0.)
    body(m,g,0,20.,5,'stone',bay=4.0,pier=.85,spandrel=.90)
    roof(m['roof'],g,20.)
    detailed_body(m,tower,20,181.,42,'stone',bay=3.05,pier=.65,spandrel=.78,depth=.42,split=False)
    roof(m['roof'],tower,181.)
    # Actual gold stepped pyramidal lantern crown, without an invented mast
    # or helipad. The central peak approaches the reported 218m height.
    m['gold']=MeshBuilder('mat_metal_champagne_bronze',base_color=(.78,.61,.28,1))
    m['crownLight']=MeshBuilder('golden_crown_luminaire',base_color=(.54,.38,.13,1),emissive=(1.,.65,.18))
    prev=tower
    tiers=[(1.,181.,188.),(.87,188.,196.),(.69,196.,203.),(.51,203.,209.),(.32,209.,215.),(.14,215.,218.)]
    for k,(f,lo,hi) in enumerate(tiers):
        fnext=tiers[k+1][0] if k<len(tiers)-1 else .045
        p=scale(tower,f);q=scale(tower,fnext+(f-fnext)*.16)
        if k:roof(m['gold'],prev.difference(p),lo)
        lower=np.asarray(p.exterior.coords[:-1]);upper=np.asarray(q.exterior.coords[:-1])
        for i,a in enumerate(lower):
            j=(i+1)%len(lower);b=lower[j];c0=upper[j];d0=upper[i]
            loft_quad(m['gold'],a,b,c0,d0,lo,hi)
            band(m['crownLight'],a,b,lo+.16,.32,.27)
            ll=np.linalg.norm(b-a)
            count=max(1,round(ll/2.4))
            for j0 in range(count+1):
                t=j0/count
                w0=a+(b-a)*t;w1=d0+(c0-d0)*t
                beam(m['gold'],xyz(w0,lo),xyz(w1,hi),.09,.13)
        roof(m['gold'],q,hi);prev=q
    night_rooms(m,tower,20,181.,(181.-20)/42,3.05,.42)
    return m,tower.centroid

# Registry ID, source footprints, reference height, number of represented buildings.
CONFIG={
 'wangchao-center':(['962239468','1020171728'],280.,1),
 'boya-times-center':(['1011581689','1020171732'],223.,1),
 'nuode-wealth-center':(['581869889','581869890','1020171745'],155.,2),
 'bodi-center':(['604681798'],150.2,1),
 'hz-tall-xiaoshan-018-604681797':(['604681797'],150.2,1),
 'hz-tall-xiaoshan-001-604681796':(['604681796','604681815','604681794','604681795','604681812','604681814'],279.7,1),
 'aoti-cr-twin-towers':(['920617149','920617148'],200.,2),
 'juri-asian-games-tower':(['605026694','581734226'],150.,2),
 'new-century-grand-hotel':(['544319782'],218.,1),
}

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only',action='append')
    selected=parser.parse_args().only
    fs=sources()
    terrain=RasterGrid(json.loads((RAW/'dem.json').read_text()))
    old=json.loads((REGION/'landmarks/registry.json').read_text())['landmarks']
    old={e['id']:e for e in old}
    patch_file=PHOTOS/'registry-geometry-patch.json'
    patches=[] if not selected or not patch_file.exists() else [v for v in json.loads(patch_file.read_text())['landmarks'] if v['id'] not in selected]
    for slug,(ids,height,tower_count) in CONFIG.items():
        if selected and slug not in selected:continue
        if old[slug].get('generator') == 'pipeline/build_hangzhou_shixin.py':
            continue
        # The registry pivot is the actual primary tower centroid, or the
        # site centroid for twin buildings. All geometry is georeferenced
        # already; the former guessed yaw is removed.
        master=geo(fs[ids[0]])
        if slug in ('nuode-wealth-center','aoti-cr-twin-towers','juri-asian-games-tower'):
            master=sh.union_all([geo(fs[i]) for i in ids[:2]])
        c=master.centroid;lon,lat=c.x,c.y;enu=LocalENU(lon,lat)
        parts={i:local(fs[i],enu) for i in ids};g=parts[ids[0]]
        alt=terrain.sample(lon,lat)
        geo_union=sh.union_all([geo(fs[i]) for i in ids])
        base=clamp_base(geo_union,enu,terrain,alt)
        focus=None
        if slug=='wangchao-center':
            m=materials((.24,.34,.44),(.72,.72,.68),(.91,.87,.75));m=wangchao(m,g,base,parts[ids[1]])
        elif slug=='boya-times-center':
            m=materials((.31,.48,.62),(.82,.86,.88),(.87,.86,.82));m=boya(m,g,base,parts[ids[1]])
        elif slug=='nuode-wealth-center':
            m=materials((.22,.37,.55),(.73,.78,.81),(.72,.70,.67));m=nuode(m,parts,base)
        elif slug in ('bodi-center','hz-tall-xiaoshan-018-604681797','hz-tall-xiaoshan-001-604681796'):
            m=materials((.30,.48,.57),(.76,.80,.80),(.79,.80,.78))
            is_c=slug.endswith('796')
            annex=None
            if is_c:
                # The same connected podium is modeled once; subtract all
                # three independent tower outlines from the shared base.
                tower_union=merge([local(fs[i],enu) for i in ['604681796','604681797','604681798']])
                annex=merge([parts[i] for i in ids[2:]]).difference(tower_union)
            m=bodi_tower(m,g,base,height,57 if is_c else (33 if slug=='bodi-center' else 34),is_c,annex)
        elif slug=='aoti-cr-twin-towers':
            m=materials((.25,.39,.53),(.76,.81,.84),(.81,.82,.82));m=aoti(m,parts,base)
        elif slug=='juri-asian-games-tower':
            m=materials((.26,.43,.56),(.74,.78,.82),(.82,.82,.80));m=juri(m,parts,base)
        else:
            m=materials((.22,.30,.35),(.66,.60,.54),(.75,.62,.49));m,focus=hotel(m,g,base)
        for key in ('led','windowLight','crownLight'):
            if key in m:m[key].emissive=[.06,.045,.025]
        artifact=write_glb(REGION/'landmarks'/f'{slug}.glb',list(m.values()),slug)
        ext=max(math.hypot(*enu.to_xz(x,y)) for p in polys(geo_union) for x,y in p.exterior.coords)
        patch=dict(old[slug])
        patch.update(lon=lon,lat=lat,baseAltM=round(alt,3),yawDeg=0,scale=1,cutoutRadiusM=0,
                     extentRadiusM=math.ceil(ext)+14,replacesOsmIds=ids,heightM=height,stats=artifact,generator=GEN,
                     author='TheWorld Contributors (Codex)')
        if focus is not None:
            patch['focusLon']=lon+focus.x/enu.m_per_lon;patch['focusLat']=lat-focus.y/enu.m_per_lat
        patch['focusDistanceM']=max(220,height*2.25)
        patch['focusPitchDeg']=10
        patches.append(patch)
        print(slug,artifact,flush=True)
    patch_file.write_text(json.dumps({'landmarks':patches,'removeIds':['hz-tall-xiaoshan-019-604681815']},ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    main()
