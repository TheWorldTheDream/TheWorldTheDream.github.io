#!/usr/bin/env python3
"""Reconstruct the three remaining named Xiaoshan commercial landmark identities.

Use the frozen vector boundaries, current exterior observations and source-reported
floor counts. Publish only the three target GLBs plus a registry patch for merge.
"""
from __future__ import annotations
import json,math,zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape,Point,Polygon,box,LineString
from shapely.affinity import scale,translate
from build_region import LocalENU,RasterGrid
from gltf_util import REPO_ROOT,MeshBuilder,write_glb
from build_san_francisco_ferry_landmarks import local_geom,edges,polys,roof,solid,wall,band,xyz
from build_san_francisco_salesforce_core import beam
from build_sydney_circular_quay_west import materials,body,detailed_body
from build_xiaoshan_reviewed_commercial import night_rooms,glazed_tower,lobby
from sync_building_provenance import inspect_glb_provenance

REGION=REPO_ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'
RAW=REPO_ROOT/'raw-sources/hangzhou/xiaoshan';EVIDENCE=REPO_ROOT/'raw-sources/xiaoshan/review-yuzhong'
GEN='pipeline/build_xiaoshan_remaining_commercial.py'
CONFIG={'aoti-impression-city':['992184074','994290593'],'infoport-bay-hq':['564564910','564564912','564850928','564850929'],'hangzhou-mixc-one':['1002484843','1002484844']}

def load(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def cw(g):return sh.orient_polygons(sh.make_valid(g),exterior_cw=True)
def inset(g,x=.90,z=.90):return cw(scale(g,x,z,origin='centroid'))
def flat_side(m,g,y0,y1):
    for a,b in edges(g):wall(m,a,b,y0,y1)

def curved_entrance(m,g,y0,y1,key,steps=2):
    """Broad glass ground-floor shopfront and recessed stone jambs."""
    detailed_body(m,g,y0,y1,steps,'glass',bay=5.2,pier=.22,spandrel=.32,depth=.24,accent=True)

def slab(m,g,y0,y1,side='white',top='roof'):
    if not g.is_empty:solid(m[side],m[top],cw(g),y0,y1)

def polygon_lip(m,g,y,depth=.45,mat='white'):
    for a,b in edges(g):band(m[mat],a,b,y,.30,depth)

def canopy_arch(m,cx,cz,y0,rx,rz,h):
    # Actual glass-covered lobe is interpreted as a curved, low-rise steel
    # framework, subordinate to the broad curved shopping-center envelope.
    n=26;j=8
    def pt(a,b):return (cx+rx*a,y0+h*math.sqrt(max(0,1-a*a))*(1-.32*b*b),cz+rz*b)
    for i in range(n):
        t=-1+2*i/n;t2=-1+2*(i+1)/n
        for k in range(j):
            u=-1+2*k/j;v=-1+2*(k+1)/j
            a,b,c,d=pt(t,u),pt(t2,u),pt(t2,v),pt(t,v)
            m['glass'].add_quad(a,d,c,b)
            if k%2==0:beam(m['white'],a,b,.13,.19)
        if i%2==0:
            for k in range(j):beam(m['steel'],pt(t,-1+2*k/j),pt(t,-1+2*(k+1)/j),.10,.17)


def aoti_mall(m,g,base):
    slab(m,g,base,0,'concrete');curved_entrance(m,g,0,10.5,'glass')
    center=g.centroid
    # Upper white/aluminium envelope as seen at the 2025 and 2026 entrances.
    # The cutout in the pale shell lies in the rounded eastern facade;
    # other sides show mostly opaque large-format panel cladding.
    for a,b in edges(g):
        v=b-a;w=np.linalg.norm(v)
        if w<.08:continue
        t=v/w;normal=np.array([-t[1],t[0]])
        east=(a[0]+b[0])/2>center.x+22 and normal[0]>.20
        if east and w>7:
            # Diagonally edged glass aperture in the otherwise solid wall.
            s0=.12;s1=.73;s2=.86;s3=.25
            lo=16.;hi=25.
            p=a+v*s0;q=a+v*s1;r=a+v*s2;s=a+v*s3
            wall(m['white'],a,b,10.5,lo)
            wall(m['white'],a,b,hi,30.3)
            m['white'].add_quad(xyz(a,lo),xyz(p,lo),xyz(s,hi),xyz(a,hi))
            m['white'].add_quad(xyz(q,lo),xyz(b,lo),xyz(b,hi),xyz(r,hi))
            m['glassAccent'].add_quad(xyz(p-normal*.08,lo),xyz(q-normal*.08,lo),xyz(r-normal*.08,hi),xyz(s-normal*.08,hi))
            for i in range(1,max(3,round(w*.60/1.6))):
                t0=i/max(3,round(w*.60/1.6));l=p+(q-p)*t0;h=s+(r-s)*t0;beam(m['steel'],xyz(l,lo),xyz(h,hi),.10,.13)
        else:wall(m['white'],a,b,10.5,30.3)
        # Deliberate diagonal seam relief on actual cladding panels. No
        # decorative imagery or copied signage; these are physical seams.
        jn=max(1,round(w/1.45))
        for j in range(jn):
            u=(j+.5)/jn;pt=a+v*u
            if east and w>7 and .09<u<.90:continue
            for y in (13.0,17.8,22.6,27.0):
                p=pt-normal*.005;q=pt+t*.60+normal*.01
                beam(m['steel'],xyz(p,y),xyz(q,min(y+3.5,30.15)),.035,.045)
        band(m['white'],a,b,10.75,.63,.90)
        band(m['white'],a,b,30.2,.55,.40)
    roof(m['roof'],g,30.3)
    # Upper landscaped roof and continuous actual ~400m running track. The
    # footprint-constrained track path and exact roof partition are estimated.
    terrace=cw(g.buffer(-5.2));slab(m,terrace,30.3,31.0,'white')
    rings=[]
    for d in np.arange(10,40,1.):
        x=terrace.buffer(-d)
        if x.is_empty:break
        p=max(polys(x),key=lambda p:p.area);rings.append((abs(p.exterior.length-400),p))
    if rings:
        route=min(rings,key=lambda kv:kv[0])[1];track=route.exterior.buffer(1.85,cap_style=1,join_style=1).intersection(terrace)
        m['track']=MeshBuilder('mat_concrete_architectural',base_color=(.66,.23,.20,1),roughness=.78)
        roof(m['track'],cw(track),31.08);roof(m['grass'],cw(route.buffer(-2.20)),31.045)
        for p in polys(route.buffer(-2.20)):
            for a,b in edges(cw(p)):band(m['white'],a,b,31.07,.055,.07)
    # The actual sixth-floor roofline has raised curved glass screens and a
    # visible ribbed glazed canopy (2025 facade / 2026 upper-level photos).
    c=terrace.centroid;canopy_arch(m,c.x+25,c.y-16,31.05,21.0,16.0,6.9)
    # A smaller, lower glazed lobe corresponds to the broad curved upper glazing.
    upper=cw(terrace.intersection(Point(c.x-27,c.y+13).buffer(31,quad_segs=12)))
    if not upper.is_empty:
        slab(m,upper,31.0,34.0,'glass');polygon_lip(m,upper,33.85,.22,'steel')
    for a,b in edges(terrace):band(m['steel'],a,b,31.45,.75,.12)
    night_rooms(m,g,.3,10.2,4.7,5.2,.23)
    return 37.95


def infoport(m,parts,base):
    # Four separate actual footprints; tiny GIS seam overlap clipped once.
    a,b,d,e=(parts[x] for x in CONFIG['infoport-bay-hq'])
    e=cw(e.difference(d));m['bronze']=MeshBuilder('mat_metal_champagne_bronze',base_color=(.58,.30,.18,1),metallic=.35)
    # A is the lower M6 hotel/office-like stone-window building on the south
    # entrance side. The 2026 listing table does not specify A's floor count.
    slab(m,a,base,0,'concrete');detailed_body(m,a,0,23.0,5,'stone',bay=3.3,pier=.60,spandrel=.62,depth=.35,accent=False)
    roof(m['roof'],a,23.0);polygon_lip(m,a,23.0,.40,'stone')
    # Government leasing inventory lists B13×3.6, D25×3.8 and E18×3.8.
    # Their tower volumes narrow relative to the mapped irregular podiums.
    # Same-letter correspondence is supported by property/address and OSM;
    # actual upper outlines are photo/area-informed, not surveyed parts.
    for label,g,high,levels,podium,area_factor in [('B',b,46.8,13,7.2,.88),('D',d,95.,25,11.4,.69),('E',e,68.4,18,7.6,.94)]:
        slab(m,g,base,0,'concrete')
        t=inset(g,area_factor,area_factor)
        body(m,g,0,podium,max(1,round(podium/3.8)),'glass',bay=4.0,pier=.20,spandrel=.41,depth=.22,accent=True)
        roof(m['roof'],cw(g.difference(t)),podium)
        n=levels-max(1,round(podium/3.8));body(m,t,podium,high-1.3,n,'glass',bay=3.25,pier=.11,spandrel=.25,depth=.15,accent=True)
        # Photo shows thin orange/bronze vertical mullions and grouped pale bands.
        for p,q in edges(t):
            v=q-p;ln=np.linalg.norm(v)
            if ln<1.2:continue
            nn=max(1,round(ln/3.30));normal=np.array([-v[1],v[0]])/ln
            for j in range(nn+1):
                if j%2:continue
                u=p+v*j/nn+normal*.045
                beam(m['bronze'],xyz(u,podium),xyz(u,high-1.35),.08,.15)
            # Four-storey paired horizontal spandrel bands express distinct facade groups.
            for yy in np.linspace(podium,high-1.35,1+max(2,round(n/4))):band(m['dark'],p,q,float(yy),.17,.20)
        slab(m,t,high-1.3,high,'dark');polygon_lip(m,t,high-.18,.18,'steel')
        night_rooms(m,t,podium+.2,high-1.5,(high-1.3-podium)/n,3.25,.15)
    return 95.


def mixc(m,g,part,base):
    slab(m,g,base,0,'concrete');curved_entrance(m,g,0,8.8,'glass')
    # Photos show a continuous mostly opaque warm beige/gold stone panel wall
    # with repeated rectangular advertising recesses and dark projecting roof trim.
    # Actual source plan contains the elongated rounded mall corner and a west annex.
    for a,b in edges(g):
        v=b-a;ln=np.linalg.norm(v)
        if ln<.18:continue
        t=v/ln;normal=np.array([-t[1],t[0]])
        wall(m['stone'],a,b,8.8,28.4)
        # Subtle joints between ceramic/stone modules appear in all 2025 photos.
        n=max(1,round(ln/2.25))
        for j in range(1,n):
            u=a+v*j/n;beam(m['dark'],xyz(u+normal*.015,9.0),xyz(u+normal*.015,28.35),.025,.027)
        for y in np.arange(11.,28.,2.25):band(m['stone'],a,b,float(y),.045,.047)
        if ln>13:
            nn=max(1,round(ln/17.5))
            for j in range(nn):
                u=(j+.5)/nn;half=min(.22,5.0/ln);p=a+v*(u-half);q=a+v*(u+half)
                # Unbranded dark display recesses, as photographed, no artwork copied.
                wall(m['dark'],p,q,13.2,21.5,.08)
                for y in (13.1,21.55):band(m['steel'],p,q,y,.18,.22)
        band(m['white'],a,b,8.85,.43,.54)
        band(m['steel'],a,b,28.5,.43,.42)
    roof(m['roof'],g,28.8)
    # Six above-ground commercial levels and a distinct narrow glass office
    # shaft attached over the nested western commercial footprint.
    # Actual 2025 exterior shows the tall shaft externally; no rooftop dome.
    t=inset(part,.79,.84);slab(m,part,28.8,31.4,'stone');curved_entrance(m,t,31.4,36.2,'glass',1)
    glazed_tower(m,t,36.2,98.,16,bay=2.25,vertical=.13,horizontal=.18,depth=.18,crown=2.2,detailed=True)
    night_rooms(m,t,36.2,95.8,3.72,2.25,.19)
    night_rooms(m,g,.2,8.6,4.2,5.2,.23)
    return 98.


def main():
    with zipfile.ZipFile(RAW/'osm.zip') as z:fs={str(f['properties']['osm_id']):f for f in json.loads(z.read('xiaoshan/building.geojson'))['features']}
    old={x['id']:x for x in load(REGION/'landmarks/registry.json')['landmarks']};terrain=RasterGrid(load(RAW/'dem.json'));patch=[];geometry={}
    for slug,ids in CONFIG.items():
        shapes=[shape(fs[id]['geometry']) for id in ids];merged=sh.union_all(shapes);c=merged.centroid;lon,lat=c.x,c.y;enu=LocalENU(lon,lat)
        part={id:cw(local_geom(shape(fs[id]['geometry']),enu,.12)) for id in ids};g=part[ids[0]]
        samples=[terrain.sample(x,y) for p in polys(merged) for x,y in p.exterior.coords];alt=round(float(np.median(samples)),3);base=min(-2.8,min(samples)-alt-2.8)
        m=materials((.22,.35,.43),(.77,.80,.81),(.85,.80,.69))
        if slug=='aoti-impression-city':height=aoti_mall(m,g,base);name='杭州奥体印象城（含山姆B1商户）';name_en='Hangzhou Olympic InCity Mall';focus=220
        elif slug=='infoport-bay-hq':height=infoport(m,part,base);name='杭州湾信息港 A、B、D、E 幢';name_en='Hangzhou Bay InfoPort — Buildings A, B, D and E';focus=380
        else:height=mixc(m,g,part[ids[1]],base);name='萧山万象汇购物中心及西侧附接办公楼';name_en='Xiaoshan MixC One Mall and Attached West Office Volume';focus=365
        file=REGION/'landmarks'/(slug+'.glb');stats=write_glb(file,list(m.values()),name_en);artifact=inspect_glb_provenance(file)
        coords=[(x,z) for v in part.values() for p in polys(v) for x,z in p.exterior.coords];extent=max(math.hypot(x,z) for x,z in coords)
        lm=dict(old[slug]);lm.update(name=name,nameEn=name_en,lon=lon,lat=lat,baseAltM=alt,yawDeg=0,scale=1,cutoutRadiusM=0,extentRadiusM=round(extent+8,1),replacesOsmIds=ids,heightM=height,generator=GEN,stats=artifact,focusDistanceM=focus,focusAltM=round(alt+height*.55,2),focusPitchDeg=23,focusYawDeg=220)
        geometry[slug]={'ids':ids,'componentOutlinesXZ':{id:[[[round(x,2),round(z,2)] for x,z in p.exterior.coords] for p in polys(v)] for id,v in part.items()},'componentAreaM2':{id:round(v.area,2) for id,v in part.items()},'baseAltM':alt,'minimumModelY':base,'perimeterGroundM':[min(samples),max(samples)],'origin':[lon,lat],'totalGLB':stats}
        patch.append(lm);print(slug,artifact['triangles'],artifact['bytes'],artifact['primitives'],height,alt,flush=True)
    save(EVIDENCE/'three-geometry-patch.json',{'landmarks':patch,'geometry':geometry})
if __name__=='__main__':main()
