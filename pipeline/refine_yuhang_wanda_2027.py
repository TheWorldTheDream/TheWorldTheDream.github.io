#!/usr/bin/env python3
"""Photo-observed AUX tower and Cangqian Wanda mall, with separate source ownership.

The four small OSM rings are reproducible architectural inputs, not generated
bulk massing. External photographs are never used as texture pixels. The mall
remains provisional where recent roof/side evidence is incomplete.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU
from gltf_util import MeshBuilder, write_glb

ROOT = Path(__file__).resolve().parents[1]
REGION = ROOT / 'asia/china/zhejiang/hangzhou/yuhang'
RAW = ROOT / 'raw-sources/hangzhou/yuhang/wanda-2027'
HEIGHT = 273.8
RINGS = {
    1451294419: [[119.9934068,30.2832030],[119.9935151,30.2828410],[119.9939704,30.2829426],[119.9938620,30.2833047]],
    1451294421: [[119.9928930,30.2836811],[119.9929632,30.2834008],[119.9931330,30.2828265],[119.9939807,30.2830054],[119.9939514,30.2831068],[119.9940897,30.2831345],[119.9939663,30.2835699],[119.9938912,30.2835583],[119.9938109,30.2838506],[119.9937601,30.2838406]],
    643268748: [[119.9927518,30.2841498],[119.9928930,30.2836811],[119.9937601,30.2838406],[119.9938109,30.2838506],[119.9938414,30.2838566],[119.9937111,30.2843532],[119.9935829,30.2848192],[119.9934941,30.2848117],[119.9935289,30.2846761],[119.9934354,30.2846537],[119.9935260,30.2843323]],
}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def disable_unverified_emission(path):
    """The shared writer enables available emissive maps by default.

    No current night photograph establishes this complex's lighting. Keep the
    shared maps bound, but explicitly disable their output on these assets.
    The binary geometry payload is preserved byte-for-byte.
    """
    data=path.read_bytes();old_length=struct.unpack_from('<I',data,12)[0]
    gltf=json.loads(data[20:20+old_length]);payload=data[20+old_length:]
    for material in gltf.get('materials',[]):material['emissiveFactor']=[0,0,0]
    text=json.dumps(gltf,separators=(',',':'),ensure_ascii=False).encode('utf-8')
    text+=b' '*((-len(text))%4)
    packed=struct.pack('<4sIII4s',b'glTF',2,20+len(text)+len(payload),len(text),b'JSON')+text+payload
    path.write_bytes(packed)
    return len(packed)


def mats():
    def slot(mid, rgb):
        return MeshBuilder(mid, material_id=mid, base_color=(*rgb,1))
    return {
        'glass': slot('mat_glass_clear_structural',(.34,.47,.55)),
        'metal': slot('mat_metal_anodized_silver',(.49,.52,.55)),
        'stone': slot('mat_stone_travertine_warm',(.74,.72,.65)),
        'bronze': slot('mat_metal_champagne_bronze',(.67,.59,.43)),
        'concrete': slot('mat_concrete_architectural',(.51,.53,.53)),
        'white': slot('mat_metal_anodized_silver',(.95,.95,.92)),
    }


def local_poly(uid, enu):
    return sh.orient_polygons(Polygon([enu.to_xz(x,y) for x,y in RINGS[uid]]), exterior_cw=True)


def polys(g):
    if g.is_empty: return []
    return [g] if g.geom_type=='Polygon' else [p for p in g.geoms if p.geom_type=='Polygon']


def edges(g):
    for p in polys(sh.orient_polygons(g,exterior_cw=True)):
        for ring in [p.exterior,*p.interiors]:
            xy=np.asarray(ring.coords)
            for a,b in zip(xy[:-1],xy[1:]):
                if np.linalg.norm(b-a)>.025: yield a,b


def pt(p,y): return float(p[0]),float(y),float(p[1])


def face(m,a,b,y0,y1,offset=0):
    u=b-a;length=np.linalg.norm(u)
    if length<.02 or y1-y0<.01:return
    n=np.array([-u[1],u[0]])/length
    p,q=a+n*offset,b+n*offset
    m.add_quad(pt(p,y0),pt(q,y0),pt(q,y1),pt(p,y1),(0,0),(length/4,0),(length/4,(y1-y0)/4),(0,(y1-y0)/4))


def roof(m,g,y):
    for p in polys(g):
        for tri in sh.constrained_delaunay_triangles(p).geoms:
            if tri.area<1e-6:continue
            xy=np.array(tri.exterior.coords)[:3]
            d1,d2=xy[1]-xy[0],xy[2]-xy[0]
            cross=d1[0]*d2[1]-d1[1]*d2[0]
            if cross>0:xy=xy[::-1]
            m.add_mesh(np.array([pt(v,y) for v in xy]),[0,1,2],nor=np.tile([0,1,0],(3,1)),uv=xy/4)


def solid(wall, top, g, low, high):
    for a,b in edges(g):face(wall,a,b,low,high)
    roof(top,g,high)


def beam(m,a,b,y,h,depth):
    mid=(a+b)/2;d=b-a
    m.add_box(float(mid[0]),y,float(mid[1]),float(np.linalg.norm(d))+.015,h,depth,yaw=math.atan2(d[1],d[0]),cap_bottom=True)


def resample(g,span):
    """Retain rounded outline while avoiding an arbitrary high-poly subdivision."""
    coords=[]
    for a,b in edges(g):
        count=max(1,round(float(np.linalg.norm(b-a))/span))
        coords.extend(a+(b-a)*i/count for i in range(count))
    return sh.orient_polygons(Polygon(coords),exterior_cw=True)


def facade(m,g,bottom,top,floors,bay=2.4,opaque=False):
    ring=resample(g,bay)
    # One observed, continuous mullion per bay; all panes are physically inset.
    for a,b in edges(ring):
        d=b-a;length=np.linalg.norm(d);u=d/length;n=np.array([-u[1],u[0]])/length
        c=(a+b)/2
        q=a+n*.07
        m['metal' if not opaque else 'bronze'].add_box(float(q[0]),(bottom+top)/2,float(q[1]),.115,top-bottom,.42,yaw=math.atan2(d[1],d[0]),cap_bottom=True)
        for k in range(floors):
            y0=bottom+(top-bottom)*k/floors;y1=bottom+(top-bottom)*(k+1)/floors
            # A slender 3D layer beam bounds every recessed glazed panel.
            beam(m['metal'] if not opaque else m['bronze'],a,b,y0,.26,.50)
            if k==floors-1:
                beam(m['metal'] if not opaque else m['bronze'],a,b,y1,.26,.50)
            face(m['glass'] if not opaque else m['stone'],a+u*.075,b-u*.075,y0+.26,y1-.16,-.42 if not opaque else -.20)
            # The back of the .42 m recess is actual geometry, without a facade grid image.
            face(m['metal'] if not opaque else m['bronze'],a,a-n*.42,y0+.26,y1-.16)
    return ring


def tower():
    source=Polygon(RINGS[1451294419]);c=source.centroid;enu=LocalENU(c.x,c.y)
    m=mats();g=local_poly(1451294419,enu)
    # The recent exterior pictures show rounded corners; the OSM ring is a
    # rectangular envelope. An 8m round-over stays inside that source envelope.
    rounded=g.buffer(-7.5).buffer(7.5,quad_segs=6)
    rounded=sh.orient_polygons(rounded,exterior_cw=True)
    solid(m['concrete'],m['concrete'],rounded,-3,0)
    facade(m,rounded,0,8,1,bay=2.3)
    # 59 storeys is source-documented; individual floor heights and the crown
    # cavity are approximations from the two inspected exterior camera views.
    facade(m,rounded,8,267.6,58,bay=2.3)
    facade(m,rounded,267.6,HEIGHT-.13,2,bay=2.3)
    inner=rounded.buffer(-.48)
    roof(m['concrete'],inner,HEIGHT-.9)
    for a,b in edges(rounded):beam(m['metal'],a,b,HEIGHT-.08,.16,.44)
    # The factual three-letter roof identification appears in both current
    # camera views. Simple original metal strokes do not copy a logo bitmap.
    a,b=max(edges(g),key=lambda ab:float((ab[0][1]+ab[1][1])/2))
    u=(b-a)/np.linalg.norm(b-a);n=np.array([-u[1],u[0]])
    sign_center=(a+b)/2+n*.75
    letters=[[(0,0),(1,3.2),(2,0)],[(0,3.2),(0,.3),(.3,0),(1.7,0),(2,.3),(2,3.2)],[(0,0),(2,3.2)]]
    for k,path in enumerate(letters):
        def at(x,y):
            p=sign_center+u*((k-1)*3.2+x-1)
            return np.array(pt(p,HEIGHT-5.6+y))
        for p,q in zip(path,path[1:]):m['white'].add_tube(at(*p),at(*q),.16,segments=6)
        if k==0:m['white'].add_tube(at(.42,1.3),at(1.58,1.3),.16,segments=6)
        if k==2:m['white'].add_tube(at(0,3.2),at(2,0),.16,segments=6)
    # Low lobby sill and a supported shallow entry canopy are visible at grade.
    solid(m['stone'],m['stone'],rounded.buffer(.30).difference(rounded),-.10,.14)
    return [v for v in m.values() if v.vertex_count],dict(lon=c.x,lat=c.y,baseAltM=5.37),rounded


def canopy(m,center,along,outward,width=28):
    """Observed white Y supports and triangulated metal entry canopy."""
    c=np.array(center);u=np.array(along);n=np.array(outward)
    yaw=math.atan2(u[1],u[0])
    # One slender central stem, bifurcating to the two visible roof supports.
    stem=np.array([c[0],.1,c[1]])
    fork=stem+[0,5.6,0]
    m['white'].add_tube(stem,fork,.28,segments=10)
    for sign in [-1,1]:
        tip=fork+np.array([u[0]*sign*4,3.6,u[1]*sign*4])
        m['white'].add_tube(fork,tip,.23,segments=10)
    for i in range(13):
        x=(i/12-.5)*width
        a=c+u*x+n*1.5;b=c+u*x+n*10
        beam(m['bronze'],a,b,9.4,.18,.12)
        if i<12:
            q=c+u*(x+width/12)+n*10
            m['bronze'].add_tube(np.array(pt(a,9.4)),np.array(pt(q,9.4)),.065,segments=4)
    for v in [1.5,10]:beam(m['bronze'],c-u*width/2+n*v,c+u*width/2+n*v,9.4,.24,.26)
    # Plain shared physical glass between the structural ribs.
    p=c-u*width/2+n*1.5;q=c+u*width/2+n*1.5;r=c+u*width/2+n*10;s=c-u*width/2+n*10
    m['glass'].add_quad(pt(s,9.34),pt(r,9.34),pt(q,9.34),pt(p,9.34))


def mall():
    geo=sh.union_all([Polygon(RINGS[i]) for i in (1451294421,643268748)])
    c=geo.centroid;enu=LocalENU(c.x,c.y);m=mats()
    tower_plan=local_poly(1451294419,enu)
    # The main tower is a distinct artifact. The mall explicitly cuts out its
    # shaft at every floor, preserving shared podium ownership without overlap.
    south=local_poly(1451294421,enu).difference(tower_plan.buffer(.05))
    north=local_poly(643268748,enu)
    all_plan=sh.union_all([south,north])
    solid(m['concrete'],m['concrete'],all_plan,-3,0)
    for part,height in [(south,24.5),(north,22.0)]:
        for k in range(5):
            lo=height*k/5;hi=height*(k+1)/5
            # Dated B3-entrance photography shows the mall's upper blue glass
            # and light mullions. Unknown sides remain a generic work model,
            # not an invented all-stone facade or a verified LoD3 release.
            facade(m,part,lo,hi,1,bay=3.3 if k==0 else 3.8)
        roof(m['concrete'],part,height)
        for a,b in edges(part):
            beam(m['stone'],a,b,height+.32,.64,.48)
        # Source-backed roof has a simple parapet, not imagined atrium domes,
        # unknown HVAC plants or copied advertising imagery.
    # Y-shaped entrance members are visible in the current public preview.
    # Position is an approximate fit to the south-west mall frontage and is
    # explicitly provisional pending site-specific facade photographs.
    frontage=[]
    for a,b in edges(all_plan):
        d=b-a;length=np.linalg.norm(d);n=np.array([-d[1],d[0]])/length
        if length>40 and n[0]<-.5:frontage.append((a,b))
    outer=max(frontage,key=lambda ab:np.linalg.norm(ab[1]-ab[0]))
    a,b=outer;u=(b-a)/np.linalg.norm(b-a);n=np.array([-u[1],u[0]])
    for f in [.32,.68]:canopy(m,a+(b-a)*f+n*2,u,n,width=24)
    return [v for v in m.values() if v.vertex_count],dict(lon=c.x,lat=c.y,baseAltM=5.37),all_plan


def main():
    for slug,build in [('aux-hangzhou-future-center-tower',tower),('cangqian-wanda-plaza',mall)]:
        builders,anchor,plan=build()
        output=REGION/'landmarks'/f'{slug}.glb'
        output.parent.mkdir(parents=True,exist_ok=True)
        stats=write_glb(output,builders,scene_name=slug)
        stats['bytes']=disable_unverified_emission(output)
        if stats['bytes']>8_000_000 or stats['triangles']>160000 or stats['primitives']>16:
            raise ValueError(f'{slug}: exceeds landmark budget: {stats}')
        save(RAW/f'{slug}-artifact.json',{'id':slug,**anchor,'stats':stats,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'sourceRings':RINGS})
        print(slug,json.dumps(stats),flush=True)


if __name__=='__main__':main()
