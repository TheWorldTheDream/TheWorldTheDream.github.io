#!/usr/bin/env python3
"""Rebuild the HGH passenger terminal landmark after the Xiaoshan base pass.

Inputs: region osm.zip, Zhejiang PBF (2026-12-31), existing dossier and
registry entry. Stages a GLB and a registry patch under raw-sources.
--publish updates this landmark's GLB and dossier only, after visual review.
"""
import argparse
import hashlib
import json
import math
import shutil
import zipfile
from pathlib import Path

import numpy as np
import osmium
import shapely as sh
from shapely.affinity import rotate

from build_region import LocalENU
import build_xiaoshan_hubs_2027 as hubs
from build_xiaoshan_hubs_2027 import (
    AIR, IDS, ROOT, REGISTRY, RAW, REPO_ROOT, SURVEY, palette, exported,
    local_geom, edges, roof, wall, solid, xyz, band, beam, read, put,
    inspect_glb_provenance, MeshBuilder,
)

OUT = RAW/'airport-2027'
PBF = REPO_ROOT/'raw-sources/pbf-cache/zhejiang.osm.pbf'
PBF_URL = 'https://download.geofabrik.de/asia/china/zhejiang/zhejiang-261231.osm.pbf'
BASE = 6.70
ANGLE = 27.25
FRAME = LocalENU(120.4275,30.2375)
UP = np.array([0.,1.,0.])
TAU = 2*math.pi
arr = np.asarray

# Full road widths shared with the airport road build. Mapped T4 includes
# the overhanging roof as well as the actual indoor area.
DECK = {1573934260:13.8,776027496:11.5,1017536021:7.4,776027490:7.4,
        1159627652:7.4,232127420:10.8,1160568083:12.8}
STREET = {232127419:10.8,776027489:10.8,1110195495:10.8,1110195497:10.8,
          1160033924:10.8,1160568081:10.8,1186573114:7.4,776029685:4.2,
          1110195494:4.2,1110195496:4.2,1159627663:4.2,1159627664:4.2,1159627665:4.2}


def local(path):
    a = math.radians(ANGLE)
    mat = arr([[math.cos(a),math.sin(a)],[-math.sin(a),math.cos(a)]])
    return arr([FRAME.to_xz(*p) for p in path])@mat


def inputs():
    with zipfile.ZipFile(RAW/'osm.zip') as source:
        wanted = set(IDS[AIR])|{1576772106}
        buildings = {f['properties']['osm_id']:rotate(
            local_geom(sh.geometry.shape(f['geometry']),FRAME,.24),ANGLE,origin=(0,0))
            for f in json.loads(source.read('xiaoshan/building.geojson'))['features']
            if f['properties']['osm_id'] in wanted}
        roads = {f['properties']['osm_id']:sh.LineString(local(f['geometry']['coordinates']))
            for f in json.loads(source.read('xiaoshan/road.geojson'))['features']
            if f['properties']['osm_id'] in (DECK|STREET)}
    buildings[1168236196] = buildings[1168236196].difference(buildings.pop(1576772106))
    bridges = {}
    cache = OUT/'jetways.json'
    digest = hashlib.sha256(PBF.read_bytes()).hexdigest()
    if cache.exists() and read(cache)['source'] == digest:
        ways = read(cache)['ways']
    else:
        ways = {}
        proc = (osmium.FileProcessor(PBF).with_locations()
                .with_filter(osmium.filter.TagFilter(('aeroway','jet_bridge'))))
        for w in proc:
            if w.is_way() and w.nodes and abs(w.nodes[0].location.lon-120.4275)<.014 and abs(w.nodes[0].location.lat-30.2375)<.011:
                ways[w.id] = [(n.location.lon,n.location.lat) for n in w.nodes]
        put(cache,dict(source=digest,ways=ways))
    for k,way in ways.items():
        bridges[int(k)] = local(way)
    assert len(bridges)==84 and len(roads)==20 and len(buildings)==8
    return buildings,roads,bridges,digest


def triangle(m,a,b,c):
    v = arr([a,b,c])
    n = np.cross(v[1]-v[0],v[2]-v[0])
    if np.linalg.norm(n)<1.e-5:
        return
    if n[1]<0:
        v = v[::-1]
        n = -n
    m.add_mesh(v,arr([0,1,2]),nor=np.tile(n/np.linalg.norm(n),(3,1)),uv=v[:,[0,2]]/4.)


def loft(m,g,h):
    """Weld the roof panel vertices and follow the analytic shell normals."""
    faces=[]
    vertices={}
    for tri in sh.constrained_delaunay_triangles(g).geoms:
        if tri.area<.0003:
            continue
        order=list(tri.exterior.coords)[:3]
        if tri.exterior.is_ccw:
            order.reverse()
        faces.extend(vertices.setdefault(v,len(vertices)) for v in order)
    if not faces:
        return
    coords=arr(list(vertices))
    x,z=coords.T
    p=np.column_stack((x,h(x,z),z))
    n=np.column_stack((h(x-.05,z)-h(x+.05,z),np.full(len(x),.10),h(x,z-.05)-h(x,z+.05)))
    n/=np.linalg.norm(n,axis=1)[:,None]
    m.add_mesh(p,arr(faces),nor=n,uv=coords/5.)


def down(m,g,y):
    for t in sh.constrained_delaunay_triangles(g).geoms:
        v=arr(t.exterior.coords)[:3]
        if t.area<1.e-5:
            continue
        if not t.exterior.is_ccw:
            v=v[::-1]
        m.add_mesh(arr([xyz(p,y) for p in v]),arr([0,1,2]),nor=np.tile(-UP,(3,1)),uv=v/4.)


def blade(m,a,b,y,width,depth=.19):
    """Continuous, three-sided exterior aluminium blade, recessed wall at rear."""
    d=b-a
    n=arr([-d[1],d[0]])/np.linalg.norm(d)
    k,l=a+n*depth,b+n*depth
    p,q=y-width*.5,y+width*.5
    wall(m,k,l,p,q)
    m.add_quad(xyz(k,q),xyz(l,q),xyz(b,q),xyz(a,q))



def fin(m,a,b,bottom,top):
    """Folded aluminium mullion: front plane and two returns into the glass."""
    u=(b-a)/np.linalg.norm(b-a)
    v=arr([-u[1],u[0]])*.20
    wall(m,a-v,a+v,bottom,top)
    wall(m,a+v,b+v,bottom,top)
    wall(m,b+v,b-v,bottom,top)


def facade(m,g,start,h,step=5.15,spacing=2.65):
    for a,b in edges(g):
        d=b-a
        length=np.linalg.norm(d)
        t=d/length
        n=arr([-t[1],t[0]])
        p,q=xyz(a,h(*a)),xyz(b,h(*b))
        m['glass'].add_quad(xyz(a,start),xyz(b,start),q,p)
        if length<.22:
            continue
        beam(m['white'],p,q,1.52,1.05)
        for y in np.arange(start+spacing,min(p[1],q[1])-.4,spacing):
            blade(m['trim'],a,b,y,.16)
        if length>8.:
            blade(m['led'],a,b,start+.37,.088,.21)
        for j in range(max(1,round(length/step))):
            c=a+d*j/max(1,round(length/step))
            top=h(*c)
            k=c+n*.05
            fin(m['trim'],k-t*.084,k+t*.084,start,top)


def old_roof(k,x,z):
    """Two nested scales of undulation along the apron beside stand 312."""
    if k in (775893373,16330394):
        # The short eastern ripple at apron level merges continuously
        # into the taller check-in bays to the west.
        high=np.clip((510.-x)/33.,0.,1.)*np.clip((z+102.)/65.,0.,1.)*np.clip((342.-z)/32.,0.,1.)
        ripple=np.clip((z+270.)/265.,0.,1.)*np.clip((580.-x)/59.,0.,1.)
        corner=np.clip((z-515)/42.,0.,1.)
        return (17.8+high*(7.82+2.82*np.cos((z-7.)*TAU/64.))
                +(1-high)*ripple*1.81*np.cos((z-7.)*TAU/32.)
                +corner*6.41*np.cos((x-499)*math.pi/68.))
    return 18.74+3.32*np.cos((x-192)*TAU/47.5)+1.19*np.cos((z-450)*math.pi/110.)


def roof_sign(m):
    """Airside nameplate above the 312 apron. Neutral geometric strokes."""
    strokes={
        'H':('0008','0444','4048'), 'A':('002840','1343'),
        'N':('00084048',), 'G':('4748080000404424',),
        'Z':('08480040',),'O':('0008484000',),'U':('08004048',),
        '杭':('1810','0626','1502','1523','4857','3676','30424454646170'),
        '州':('282211','4840','7870','1503','3533','6553'),
    }
    for i,ch in enumerate('杭HANGZHOU州'):
        k=.89 if ch in '杭州' else .47
        z0=178. if i==0 else (219. if i==9 else 186.+(i-1)*4.)
        base=29.43
        for line in strokes[ch]:
            pts=[(469.6,base+int(y)*k,225.-(z0-178.)-int(x)*k) for x,y in zip(line[0::2],line[1::2])]
            for a,b in zip(pts,pts[1:]):
                beam(m['red'] if k>.5 else m['metal'],a,b,.5*k,.64*k)
        beam(m['metal'],(469.,22.7,z0),(469.,29.27,z0),.22,.24)
    beam(m['metal'],(469.,29.3,177.),(469.,29.3,226.),.59,.41)
    beam(m['metal'],(469.,31.5,185.),(469.,31.5,218.),.24,.23)


def doors(m,g):
    """Recessed service panels at the apron-facing concrete sill."""
    for a,b in edges(g):
        d=b-a
        ln=np.linalg.norm(d)
        if ln<20:
            continue
        t=d/ln
        n=arr([-t[1],t[0]])
        for j in range(max(1,round(ln/27))):
            p=a+d*(j+.5)/max(1,round(ln/27))+n*.049
            wall(m['dark'],p-t*3.12,p+t*3.12,.07,3.78)
            blade(m['trim'],p-t*3.38,p+t*3.38,3.97,.57,.55)
            wall(m['glass'],p-t*2.92,p+t*2.92,.16,3.59,.04)
            wall(m['metal'],p-t*.135,p+t*.135,.16,3.59,.071)
            wall(m['trim'],p-t*2.92,p+t*2.92,2.68,2.86,.071)


def old_terminals(m,gs):
    for k in (16330394,775893371,775893373,775896972,1165474208,1168236196):
        g=gs[k]
        if k in (775896972,1165474208,1168236196):
            solid(m['base'],m['trim'],g,-5.,4.9)
            facade(m,g,4.9,lambda x,z:11.,step=4.3)
            roof(m['white'],g,11.)
            continue
        # Split the mapped roof into narrow transverse strips. Each cut
        # follows the same height function as the scalloped curtain wall.
        h=lambda x,z:old_roof(k,x,z)
        ext=sh.segmentize(g,6.1)
        solid(m['base'],m['trim'],g,-6.,4.85)
        doors(m,g)
        facade(m,ext,4.85,h,5.9,3.33)
        x0,z0,x1,z1=g.bounds
        for x in np.arange(x0,x1,11.):
            strip=g.intersection(sh.box(x,z0-1,x+11.,z1+1))
            loft(m['white'],sh.segmentize(strip,3.85),h)
        if k!=775893371:
            for z in np.arange(7 if k==775893373 else 135,z1-6,64.):
                if z>320:
                    break
                for x in np.arange(392.,470.,8.):
                    a,b=(x,h(x,z)+.22,z),(x+8,h(x+8,z)+.22,z)
                    beam(m['sky'],a,b,4.2,.5)
            if k==775893373:
                for a,b in [((498,-353),(498,-47)),((510,-352),(696,-352)),((530,60),(692,60))]:
                    count=math.ceil(math.dist(a,b)/4.7)
                    pts=[(x,h(x,z)+.134,z) for x,z in np.linspace(a,b,count+1)]
                    for p,q in zip(pts,pts[1:]):
                        beam(m['sky'],p,q,3.62,.58)
        else:
            for x in np.arange(192,383,47.5):
                beam(m['sky'],(x,h(x,405)+.18,405),(x,h(x,473)+.32,473),3.7,.84)


def brace(m,a,b,w):
    """Thin folded braces use two intersecting strips to keep distant piers cheap."""
    a,b=arr(a),arr(b)
    side=np.cross(b-a,UP)
    side=side/np.linalg.norm(side)*w*.5
    top=np.cross(b-a,side)/np.linalg.norm(b-a)
    m.add_quad(a+side,b+side,b-side,a-side)
    m.add_quad(a+top,b+top,b-top,a-top)


def bridge(m,p,q,r,fixed):
    """Elevated fixed glass trunk, hinged rotunda and telescoping apron end."""
    if fixed:
        axis=q-p
        length=np.linalg.norm(axis)
        u=axis/length
        v=arr([-u[1],u[0]])
        p=p-u*.61
        band(m['glass'],p,q,7.84,3.24,3.56)
        for y,k in [(6.14,'metal'),(9.55,'white')]:
            band(m[k],p,q,y,.48,4.07)
        for side in (-1,1):
            starts=np.linspace(p+v*side*1.85,q+v*side*1.85,max(3,round(length/5))+1)
            for j,(a,b) in enumerate(zip(starts,starts[1:])):
                y=6.35 if j%2 else 9.29
                brace(m['fold'],xyz(a,y),xyz(b,15.64-y),.19)
    m['metal'].add_cylinder(q[0],-2.6,q[1],.67,.67,8.38,8)
    m['trim'].add_cylinder(q[0],5.71,q[1],2.19,2.19,4.14,10)
    m['white'].add_cylinder(q[0],9.84,q[1],2.34,2.34,.33,10)
    # The OSM line continues to the stand position. The passenger cabin
    # stops short of the stand centre; no aircraft or traffic is assumed.
    u=(r-q)/np.linalg.norm(r-q)
    v=arr([-u[1],u[0]])
    far=q+u*min(18.6,np.linalg.norm(r-q)*.69)
    pivot=(q+far)*.5
    a,b,c=arr(xyz(q,7.78)),arr(xyz(pivot,7.19)),arr(xyz(far,6.6))
    for j,(start,end) in enumerate(((a,b),(b,c))):
        beam(m['glass'],start,end,3.15-j*.3,2.95-j*.2)
        beam(m['trim'],start+UP*1.5,end+UP*1.5,3.39-j*.21,.28)
        beam(m['dark'],start-UP*1.5,end-UP*1.5,3.44-j*.23,.31)
    band(m['dark'],far-u*1.29,far+u*1.26,6.45,3.41,3.48)
    for side in (-1,1):
        pt=far-u*2.42+v*side*1.28
        band(m['metal'],pt-u*.24,pt+u*.24,2.55,5.32,.37)
        band(m['dark'],pt-u*.64,pt+u*.64,.53,1.06,.62)


def plate(m,poly,h,depth=.74):
    solid(m['base'],m['trim'],poly,h-depth,h)
    down(m['metal'],poly,h-depth)


def court(m,road,t4):
    """Make a flush curb measured perpendicular to the approach centreline."""
    points=arr(road.coords)
    h,dx,z0,z1=(13.5,6.9,1.,349.) if t4 else (9.4,5.4,-24.,339.)
    order=points[(points[:,1]<z1+50)&(points[:,1]>z0-50)]
    if not t4:
        order=order[order[:,0]>360]
    z=order[:,1][::-1]
    x=order[:,0][::-1]
    assert np.all(np.diff(z)>0)
    ds=np.unique(np.r_[z0,z[(z>z0)&(z<z1)],z1])
    facex=lambda s:np.interp(s,z,x)+(22.4 if t4 else 21.05)
    walk=[]
    for lo,hi in zip(ds,ds[1:]):
        a,b=np.interp([lo,hi],z,x)
        w=dx*math.sqrt(1+((b-a)/(hi-lo))**2)
        walk.append(sh.Polygon([(a+w,lo),(b+w,hi),(facex(hi)+.45,hi),(facex(lo)+.45,lo)]))
    platform=sh.union_all(walk).simplify(.04)
    plate(m,platform,h)
    # Beam-and-column arrivals level photographed at T3. T4 supports occupy
    # the sheltered sidewalk only, set back from the viaduct traffic lanes.
    for j,s in enumerate(np.linspace(z0+4,z1-5,25)):
        px=np.interp(s,z,x)+dx+2.89
        m['white'].add_cylinder(px,-3.8,s,.59,.59,h+3.16,10)
        m['trim'].add_box(px+3.73,h-1.02,s,10.76,.67,.79)
        if j%3==1:
            p=facex(s)
            m['trim'].add_box(p-2.57,h+4.97,s,6.11,.41,10.63)
            # Dark recessed arrivals storefronts sit above the higher
            # landside pavement, beneath the independent departures walk.
            m['glass'].add_box(p-.16,5.49,s,.6,5.24,9.89)
            for shaft in (-4.82,-1.61,1.61,4.82):
                m['trim'].add_box(p-.52,5.44,s+shaft,.25,5.29,.172)
            m['led'].add_box(p-.57,7.94,s,.16,.18,9.85)
            m['led'].add_box(p-5.67,h+4.94,s,.14,.23,10.6)
            for u in (-4.8,4.8):
                m['trim'].add_box(p-4.88,h+2.46,s+u,.33,4.92,.33)
            for u in (-3.2,0,3.2):
                m['dark'].add_box(p-.58,h+1.88,s+u,.28,3.76,.15)
    if not t4:
        return None
    return sh.Polygon([(-800.,-90.),(facex(z0)-23.,-90.)]+
            [(facex(k),k) for k in ds]+[(facex(z1)-23.,397.),(-800.,397.)])


def cap_height(x,z):
    # ECADI's double curvature has a higher centre and turned-up end eaves.
    t=(z-161)/233.
    r=(x+180.)/(112.+46*t*t)
    return 43.09-4.72*r*r-14.43*t*t+9.07*t**6


def skylight(m,x,z,rx,rz):
    points=arr([[x+rx,z],[x,z-rz],[x-rx,z],[x,z+rz]])
    top=(x,cap_height(x,z)+1.,z)
    for a,b in zip(points,np.roll(points,-1,axis=0)):
        p,q=arr(xyz(a,cap_height(*a))),arr(xyz(b,cap_height(*b)))
        triangle(m['sky'],p+UP*.28,q+UP*.28,top)
        beam(m['metal'],p+UP*.06,q+UP*.06,.76,.64)
        brace(m['fold'],(p+q)*.5+UP*.34,top,.18)
        brace(m['cool'],p-UP*.31,q-UP*.31,.105)
    return sh.Polygon(points)


def t4_cap(m,g,front,clear):
    inside=g.difference(front).intersection(sh.box(-500.,-63.,-20.,376.))
    inside=sh.segmentize(inside,9.8)
    facade(m,inside,13.5,lambda x,z:cap_height(x,z)-.92,4.2,3.23)
    roofline=sh.segmentize(g.intersection(sh.box(-500.,-72.,-20.,391.5)),8.8)
    # Through-cut, upstanding diamond lanterns between the leaf supports.
    holes=[]
    for i,z in enumerate(np.linspace(-43.,363.,9)):
        w=42.6+9.9*((z-160)/220.)**2
        for j in range(-2,3):
            x=-183+j*w
            holes.append(skylight(m,x,z,11.87,16.26))
    holes.append(skylight(m,-53.,163.,16.3,23.8))
    assert all(roofline.contains(p) for p in holes)
    poly=roofline.difference(sh.union_all(holes))
    for x in np.arange(-350.,-22.,14.):
        strip=poly.intersection(sh.box(x,-100.,x+14.,433.))
        loft(m['cap'],sh.segmentize(strip,15.),cap_height)
    for a,b in edges(roofline):
        if np.linalg.norm(a-b)>.09:
            p,q=arr(xyz(a,cap_height(*a))),arr(xyz(b,cap_height(*b)))
            beam(m['white'],p-UP*.48,q-UP*.48,1.94,1.48)
            beam(m['led'],p-UP*1.28,q-UP*1.28,.23,.20)
    # Eight outdoor supports under the west eave; the other 32 are
    # positioned beneath the roof in the check-in volume.
    count=0
    for z in np.linspace(-17.6,337.6,8):
        for j in range(5):
            if j:
                x=-183+(j-2.5)*(42.6+9.9*((z-160)/220.)**2)
            else:
                r=front.intersection(sh.LineString([(-790.,z),(0.,z)]))
                x=r.bounds[2]-6.2
            assert not clear.intersects(sh.Point(x,z).buffer(.98))
            y=cap_height(x,z)
            count+=1
            for h,a,b,d in ((13.35,.86,1.52,y-21.79),(y-8.44,1.52,3.27,4.07),
                            (y-4.37,3.27,6.75,3.72)):
                m['white'].add_cylinder(x,h,z,a,b,d,10,cap_top=False)
    assert count==40


def t4(m,g,roads):
    upper=sh.union_all([roads[k].buffer(w/2+1.38,quad_segs=3) for k,w in DECK.items()])
    lower=sh.union_all([roads[k].buffer(w/2+1.47,quad_segs=3) for k,w in STREET.items()])
    front=court(m,roads[1573934260],True)
    court(m,roads[232127420],False)
    # Opening at 8 m isolates the mapped elevated gate fingers from the
    # much wider continuous concourse. Both layers retain their OSM outline.
    broad=g.buffer(-8.,join_style=2).buffer(8.04,join_style=2)
    bridge_area=g.difference(broad).intersection(sh.box(-750,-450,300,-130))
    bridge_area=sh.union_all([p for p in sh.get_parts(bridge_area) if p.area>28.])
    broad=sh.difference(g,bridge_area,grid_size=.0125).buffer(-.165,join_style=2).buffer(.165,join_style=2)
    upperhall=broad.difference(front).difference(upper).simplify(.165)
    ground=upperhall.difference(lower).simplify(.165)
    solid(m['base'],m['trim'],ground,-6.2,4.65)
    doors(m,ground)
    for a,b in edges(ground):
        wall(m['glass'],a,b,4.65,10.13)
    soffit=upperhall.difference(ground)
    down(m['trim'],soffit,10.11)
    for a,b in edges(upperhall):
        wall(m['trim'],a,b,10.11,10.63)
        wall(m['glass'],a,b,10.63,13.5)
    plate(m,upperhall,13.5,.65)
    # Erect the elevated branches, including the narrow transverse link
    # at the southeast corner. Subtract the main check-in lobby above.
    apron=upperhall.difference(sh.box(-500.,-63.,-20.,376.))
    roof(m['white'],apron,17.6)
    for a,b in edges(apron):
        wall(m['glass'],a,b,13.5,17.6)
        d=b-a
        ln=np.linalg.norm(d)
        if ln<1.0:
            continue
        blade(m['white'],a,b,17.41,.61,.61)
        blade(m['led'],a,b,16.95,.126,.27)
        for y in (7.15,11.83,15.45):
            if y>10. or sh.Point((a+b)/2).distance(lower)>1.:
                blade(m['trim'],a,b,y,.17,.225)
        t=d/ln
        n=arr([-t[1],t[0]])
        steps=max(1,round(ln/5.8))
        for j in range(steps):
            p=a+d*j/steps+n*.066
            y0=4.65 if sh.Point(p).distance(lower)>1. else 10.15
            fin(m['trim'],p-t*.104,p+t*.104,y0,17.58)
    for a,b in edges(bridge_area):
        d=b-a
        ln=np.linalg.norm(d)
        wall(m['metal'],a,b,5.67,6.42)
        wall(m['glass'],a,b,6.42,9.77)
        wall(m['white'],a,b,9.77,10.17)
        if ln>6:
            count=round(ln/5.)
            for j in range(count):
                q=a+d*j/count
                fin(m['metal'],q,q+d/ln*.22,6.34,9.85)
    roof(m['white'],bridge_area,10.17)
    down(m['metal'],bridge_area,5.67)
    for x,z0,z1 in ((-630.,-316.,-146.),(-170.,-322.,-170.),(163.,-319.,-141.)):
        m['sky'].add_box(x,17.82,(z0+z1)/2,5.76,.49,z1-z0)
        for k in np.arange(z0,z1,9.44):
            m['trim'].add_box(x,18.1,k,6.57,.13,.21)
    t4_cap(m,g,front,upper)


def control(m,g):
    x,z=g.centroid.coords[0]
    for y0,y1,r0,r1,key in [
        (-5.,4.,7.15,7.15,'base'),(4.,66.,7.13,5.78,'trim'),
        (66.,73.,5.78,6.15,'white'),(73.,76.,6.15,8.45,'dark'),
        (76.,84.,8.45,11.16,'white'),(84.,85.,11.16,11.49,'metal'),
        (85.,90.,11.49,12.15,'glass'),(90.,91.,12.44,12.44,'white'),
        (91.,92.,7.84,7.11,'trim'),(92.,94.1,5.5,5.5,'dark')]:
        m[key].add_cylinder(x,y0,z,r0,r1,y1-y0,24)
    for j in range(4):
        a,b=j*math.pi/8,(j+1)*math.pi/8
        m['white'].add_cylinder(x,94.1+5.4*math.sin(a),z,
                         5.4*math.cos(a),max(.071,5.4*math.cos(b)),
                         5.4*(math.sin(b)-math.sin(a)),24)
    for j in range(24):
        v=arr([math.cos(TAU*j/24),math.sin(TAU*j/24)])
        c=arr([x,z])
        beam(m['metal'],xyz(c+v*11.53,85),xyz(c+v*12.21,90),.19,.26)
        beam(m['sky'],xyz(c+v*9.16,78),xyz(c+v*10.71,82.34),1.2,.136)
        if j%2==0:
            beam(m['glass'],xyz(c+v*7.13,4),xyz(c+v*5.77,66),1.83,.127)
    for y in (66.,69.,72.):
        m['white'].add_cylinder(x,y,z,6.71,6.71,.72,24)
    m['led'].add_cylinder(x,99.26,z,1.42,.64,.24,16)


def geometry():
    gs,roads,bridges,digest=inputs()
    m=palette()
    m['white']=MeshBuilder('mat_metal_anodized_silver',base_color=(1.,.996,.964,1),metallic=.135,normal_scale=.08)
    m['trim']=MeshBuilder('mat_metal_anodized_silver',base_color=(.79,.85,.88,1),metallic=.26,normal_scale=.11)
    m['glass']=MeshBuilder('mat_glass_clear_structural',base_color=(.126,.43,.48,1),emissive=(.028,.078,.093))
    m['sky']=MeshBuilder('mat_glass_clear_structural',base_color=(.13,.3,.46,1),emissive=(.041,.067,.101))
    m['fold']=MeshBuilder('mat_metal_anodized_silver',base_color=(.78,.84,.87,1),metallic=.22,normal_scale=.07,double_sided=True)
    m['cool'].double_sided=True
    m['cap']=MeshBuilder('mat_metal_anodized_silver',base_color=(.985,.98,.97,1),metallic=.09,normal_scale=.06,double_sided=True)
    old_terminals(m,gs)
    roof_sign(m)
    t4(m,gs[776023304],roads)
    for k,path in bridges.items():
        if k<1199021488:
            p,q,r=path[0],path[1],path[-1]
            if k in (1021978524,1021978558):
                q=path[2]
            bridge(m,p,q,r,True)
        else:
            # OSM direction alternates. Attach the end closest to the glass
            # finger. The original polygon provides the entire fixed part.
            g=gs[776023304]
            if sh.Point(path[0]).distance(g)>sh.Point(path[-1]).distance(g):
                path=path[::-1]
            bridge(m,path[0],path[0],path[1],False)
    control(m,gs[1177045534])
    return m,bridges,digest


PHOTOS = [
    ('https://commons.wikimedia.org/wiki/File:B-5383%E5%9C%A8%E6%9D%AD%E5%B7%9E%E8%90%A7%E5%B1%B1%E5%9B%BD%E9%99%85%E6%9C%BA%E5%9C%BA_02.jpg',
     'https://upload.wikimedia.org/wikipedia/commons/8/80/B-5383%E5%9C%A8%E6%9D%AD%E5%B7%9E%E8%90%A7%E5%B1%B1%E5%9B%BD%E9%99%85%E6%9C%BA%E5%9C%BA_02.jpg',
     'Liuxingy',
     'CC BY-SA 4.0',
     '2025-09-19',
     '19 September 2025, 10:30:36',
     'external-camera',
     '朝机坪和航站楼取景，拍摄点高度与设备未知。',
     '312 机位后可见连续起伏的小跨檐线、背后的大跨波形屋面与屋顶杭州字样，登机桥架在机坪上方。'),
    ('https://commons.wikimedia.org/wiki/File:B-5383%E5%9C%A8%E6%9D%AD%E5%B7%9E%E8%90%A7%E5%B1%B1%E5%9B%BD%E9%99%85%E6%9C%BA%E5%9C%BA_01.jpg',
     'https://upload.wikimedia.org/wikipedia/commons/3/3e/B-5383%E5%9C%A8%E6%9D%AD%E5%B7%9E%E8%90%A7%E5%B1%B1%E5%9B%BD%E9%99%85%E6%9C%BA%E5%9C%BA_01.jpg',
     'Liuxingy',
     'CC BY-SA 4.0',
     '2025-09-19',
     '19 September 2025, 10:30:38',
     'external-camera',
     '朝机坪和航站楼取景，拍摄点高度与设备未知。',
     '312 与 313 机位一带能辨认双层金属檐边、青色竖框玻璃、机坪层实体基座及封闭登机廊。'),
    ('https://commons.wikimedia.org/wiki/File:China_United_Airlines_Boeing_737-89P_B-1471_at_HGH_20250613.jpg',
     'https://upload.wikimedia.org/wikipedia/commons/4/4a/China_United_Airlines_Boeing_737-89P_B-1471_at_HGH_20250613.jpg',
     'JULIANISME',
     'CC BY-SA 4.0',
     '2025-06-13',
     '13 June 2025, 17:17:12',
     'external-camera',
     '朝机坪和航站楼取景，拍摄点高度与设备未知。',
     '323 和 324 机位附近的登机桥与浅色檐口相接，指廊端部向上拱起，玻璃墙面有连续水平分格。'),
    ('https://commons.wikimedia.org/wiki/File:Shandong_Airlines_Boeing_737-85N_B-5649_at_HGH_20250613.jpg',
     'https://upload.wikimedia.org/wikipedia/commons/f/fc/Shandong_Airlines_Boeing_737-85N_B-5649_at_HGH_20250613.jpg',
     'JULIANISME',
     'CC BY-SA 4.0',
     '2025-06-13',
     '13 June 2025, 17:14:17',
     'external-camera',
     '朝机坪和航站楼取景，拍摄点高度与设备未知。',
     '323 与 324 机位可见高低两道玻璃廊桥、斜撑式腹杆、端头设备箱及折叠套筒。'),
    ('https://commons.wikimedia.org/wiki/File:Loong_Air_Airbus_A320-251N_B-307G_at_HGH_20250613.jpg',
     'https://upload.wikimedia.org/wikipedia/commons/c/cf/Loong_Air_Airbus_A320-251N_B-307G_at_HGH_20250613.jpg',
     'JULIANISME',
     'CC BY-SA 4.0',
     '2025-06-13',
     '13 June 2025, 17:30:38',
     'external-camera',
     '朝机坪和航站楼取景，拍摄点高度与设备未知。',
     '322 机位后是清晰的横向金属分带、深青色多格玻璃幕墙和浅色圆柱。'),
    ('https://commons.wikimedia.org/wiki/File:Hangzhou_Airport_Terminal_4_departures_(55111143192).jpg',
     'https://upload.wikimedia.org/wikipedia/commons/a/a7/Hangzhou_Airport_Terminal_4_departures_%2855111143192%29.jpg',
     'Scott Edmunds',
     'CC BY 4.0',
     '2025-10-27',
     '27 October 2025, 09:54:32',
     'interior',
     '出发大厅室内，机位离地高度未知。',
     'T4 国际出发区的白色柱头呈连续外展曲面，柱旁有圆角采光口，玻璃幕墙上缘靠近吊顶。'),
]


def record(stats,extent,height,ways,digest,sha):
    rec=next(r for r in read(REGISTRY)['landmarks'] if r['id']==AIR)
    audit=read(ROOT/'building'/(AIR+'.json'))['architecturalAudit']
    photos={r['descriptionUrl']:r for r in audit['photoReferences']}
    for url,img,author,license,capture,stamp,view,height_note,observation in PHOTOS:
        photos[url]=dict(descriptionUrl=url,imageUrl=img,author=author,license=license,
             sourceType='camera-photo',viewType=view,captureDate=capture,
             dateEvidence='Wikimedia Commons 原文件页列出的拍摄时间为 '+stamp+'。',
             viewHeightEvidence=height_note,observation=observation)
    audit.update(
        architect='T4 由华东建筑设计研究院牵头设计。较早各期团队未逐一核定。',
        architecturalHeightM=height,
        structuralSystem='T4 采用分叉钢柱支承大跨双向曲面空间网架，菱形天窗周边有封边桁架。旧航站楼为起伏的连续屋盖，外侧为玻璃幕墙。塔台采用独立筒身。',
        keyFeaturesVerified=[
          '机场集团资料确认 T4 主楼与南北两道水平长廊、北侧三条指廊相连。主楼地上四层，局部五层，地下两层。',
          'T4 室内 32 根、室外 8 根荷叶柱。主屋面中央较高、两端近檐口上翘，菱形天窗与白色外展柱头配合采光。2025 年和 2026 年出发厅照片均可见柱头与弧边采光口。',
          '312 机位一侧的旧楼有两种尺度的波浪形檐线及杭州字样。322 至 324 机位一侧的玻璃幕墙有密集横竖分格，登机桥设有斜腹杆及伸缩段。',
          '北三指廊有白色实体外壁、钢框玻璃登机桥和立柱支座。T3 到达层设圆柱、外露横梁和成排玻璃门。',
          '八个 OSM 建筑轮廓确定四座航站楼、三段连廊与独立塔台的位置。84 条 OSM 登机桥轴线确定铰接点和机坪方向。'],
        modelAssumptions=[
          '机场跑道端点公开标高 6.70 米作为空侧共同基准。出发步道与道路层共用 T4 20.20 米、T1 和 T3 16.10 米的估计标高。连廊底板按下穿地面道路留空，净高与通道划分供场景模拟。',
          'T4 屋盖以工程报道的约 44 米为高度参考，曲率和 45 个常规采光口及 1 个东侧采光口的排布为拟合。只模拟出发大厅上方结构，未建地下空间。旧楼拱跨、杭州字样的位置、低区门窗及挑檐尺度由照片估算。',
          '2019 年浙江在线报道塔台工作区约 88 米，模型保留总高 99.5 米估计，顶部罩体与外立面比例暂未取得近期实测。T2 屋面细节和各期运营状态未逐一核实。',
          '登机桥固定段沿航站轮廓或桥线建模，可动段按 OSM 转折方向缩短至机位中心线之前。转角、支座、廊桥宽度和收放状态均为近似。',
          'T4 西侧 OSM 边线包含出发层挑檐，玻璃幕墙相对高架落客区内退。独立换乘中心和酒店保留在背景，1168236196 连廊剔除已由独立屋盖 1576772106 占用部分。',
          '本次实景照片只支持以上可见部位，未取得带近期确切拍摄日期的全航站楼垂直航拍。工程文件用于核查设计事实，未据其早期资料认定现状。'],
        referenceSources=list(dict.fromkeys([*audit['referenceSources'],
             'https://zjairports.com/newNewsinfor.html?id=1922&type=4',
             'https://www.hzairport.com/media/detail/id/5180.html',
             'https://www.thepaper.cn/newsDetail_forward_20229663',
             'https://bbs.co188.com/thread-10342923-1-1.html',
             'https://www.hzxsairport.com/en/tender/detail/id/4743.html',
             'https://www.hzairport.com/survey/capability.html',
             'https://upload.wikimedia.org/wikipedia/commons/e/e6/ZSHC-1A.pdf',
             'https://zjnews.zjol.com.cn/zjnews/hznews/201904/t20190411_9874712.shtml',
             PBF_URL])),
        footprintSources=dict(attribution='© OpenStreetMap contributors, ODbL 1.0',
             archive=PBF_URL,sha256=digest,jetBridgeWays=sorted(ways),
             departureViaductWays=sorted(DECK),gradeRoadWays=sorted(STREET)),
        photoReferences=list(photos.values()),photoReviewDate=SURVEY,
        photoReviewedSha256=sha,recentPhotoVerified=True)
    audit['nightLighting']['signature']='出发层雨棚、指廊与挑檐设暖光，T4 菱形天窗边缘设冷光，塔台顶部设信号灯。夜景配色为示意。'
    rec.update(audit=audit,stats=stats,extentRadiusM=extent,heightM=height,baseAltM=BASE,
               description='四座航站楼以连廊相接。T4 的菱形天窗和荷叶柱、旧楼波浪形屋盖、分层进出港步道及 84 条登机桥按实景与地图重建。',
               descriptionEn='Four terminals with T4 diamond skylights and flared columns, undulating older concourses, separate arrival and departure levels, and 84 mapped jet bridges.',
               generator='pipeline/build_xiaoshan_airport_2027.py')
    return rec


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--reviewed-sha',help='SHA-256 of the staged GLB after visual comparison')
    opts=parser.parse_args()
    stage=OUT/'model'
    (stage/'landmarks').mkdir(parents=True,exist_ok=True)
    m,ways,digest=geometry()
    hubs.ROOT=stage
    try:
        stats,extent,h=exported(m,ANGLE,AIR)
    finally:
        hubs.ROOT=ROOT
    staged=stage/'landmarks'/(AIR+'.glb')
    sha=inspect_glb_provenance(staged)['sha256']
    print('Staged SHA-256',sha)
    if not opts.publish:
        return
    if opts.reviewed_sha!=sha:
        parser.error('Pass --reviewed-sha for the exact staged file checked against dated photographs.')
    rec=record(stats,extent,h,ways,digest,sha)
    shutil.copyfile(staged,ROOT/rec['file'])
    hubs.save_dossier(rec)
    put(OUT/'registry-final-patch.json',dict(landmarks=[rec],removeIds=[]))


if __name__=='__main__':
    main()
