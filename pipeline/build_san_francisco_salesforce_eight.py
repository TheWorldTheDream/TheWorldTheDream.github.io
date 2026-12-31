#!/usr/bin/env python3
"""Eight independently researched Transbay towers, with actual floorplates, profiles,
and reconstructed physical facade relief. Source citations in individual dossiers."""
import math,json
from pathlib import Path
import numpy as np
import shapely as sh
from shapely import affinity
from shapely.geometry import Polygon,box
from build_region import LocalENU,RasterGrid
from build_san_francisco_ferry_landmarks import local_geom,edges,polys,roof,solid,wall,band,xyz,facade
from build_san_francisco_salesforce_core import beam
from gltf_util import REPO_ROOT,MeshBuilder,write_glb

REGION=REPO_ROOT/'north-america/united-states/california/san-francisco/salesforce-transbay'
RAW=REPO_ROOT/'raw-sources/san-francisco'
BASE=RAW/'salesforce-transbay'
BUILDINGS={
    72963089:('millennium-tower',196.6,58),
    611390934:('park-tower-transbay',184.5,43),
    79377216:('jpmorgan-chase-building',128.,31),
    127460048:('535-mission-street',115.4,26),
    80296717:('222-second-street',112.8,26),
    192883913:('199-fremont-street',111.3,27),
    80296740:('101-second-street',108.,26),
    256065251:('50-beale-street',100.,23),
}
ATTACH=[80296709,80296716,80296724]
def main_shapes():
    result={}
    for line in (RAW/'planning/osm-footprints.jsonl').open():
        d=json.loads(line);i=int(d['id'].split('/')[-1])
        if i in BUILDINGS or i in ATTACH:
            result[i]=(d,sh.from_wkb(bytes.fromhex(d['wkb'])))
    return result

def materials(glass,frame,stone=(.91,.90,.84)):
    return dict(
        glass=MeshBuilder('mat_glass_clear_structural',base_color=(*glass,1),emissive=(.035,.045,.058)),
        glassAccent=MeshBuilder('mat_glass_clear_structural',base_color=(*(min(1,c*1.27) for c in glass),1),emissive=(.02,.025,.03)),
        steel=MeshBuilder('mat_metal_anodized_silver',base_color=(*frame,1)),
        dark=MeshBuilder('mat_metal_anodized_silver',base_color=(.19,.23,.25,1)),
        stone=MeshBuilder('mat_stone_travertine_warm',base_color=(*stone,1)),
        concrete=MeshBuilder('mat_concrete_architectural',base_color=(.62,.64,.63,1)),
        roof=MeshBuilder('mat_concrete_architectural',base_color=(.48,.50,.51,1)),
        led=MeshBuilder('mat_led_accent_secondary',base_color=(1.,.9,.68,1),emissive=(1.,.76,.48)),
        grass=MeshBuilder('roof_terrace_planting',base_color=(.26,.40,.15,1),roughness=.9),
        railing=MeshBuilder('mat_glass_clear_structural',base_color=(.66,.76,.81,1),emissive=(.02,.025,.03)),
    )

def clip_uv(g,umin=-1000,vmin=-1000,umax=1000,vmax=1000):
    # U NE direction, V SE direction, aligned to the actual city street grid.
    rotated=affinity.rotate(g,45,origin=(0,0))
    return sh.orient_polygons(affinity.rotate(rotated.intersection(box(umin,vmin,umax,vmax)),-45,origin=(0,0)),exterior_cw=True)

def floor_curtain(m,g,y0,y1,bay=2.3,pier=.13,spandrel=.20,depth=.16,wide=False,seed=0):
    """Curtain-wall glazing recessed behind physical horizontal and vertical aluminum profiles."""
    for a,b in edges(g):
        delta=b-a;length=np.linalg.norm(delta)
        if length<.12:continue
        tangent=delta/length;n=np.array([-tangent[1],tangent[0]])
        count=max(1,round(length/bay));span=length/count
        wall(m['glass'],a,b,y0,y1,-depth)
        wall(m['steel'],a,b,y0,y0+spandrel)
        # Upper and lower projections are actual geometric faces.
        m['steel'].add_quad(xyz(a,y0+spandrel),xyz(b,y0+spandrel),xyz(b-n*depth,y0+spandrel),xyz(a-n*depth,y0+spandrel))
        for k in range(count+1):
            p=a+delta*k/count
            p0=p-tangent*min(pier*.5,span*.22);p1=p+tangent*min(pier*.5,span*.22)
            wall(m['steel'],p0,p1,y0+spandrel,y1)
            if wide and k<count:
                q=p+delta/count
                wall(m['glassAccent'],p+delta/count*.4,q,y0+spandrel,y1,-depth+.035)
            if k<count and (k*7+seed*11+int(abs(a[0])*5))%39==6:
                p0=p+delta/count*.13;p1=p+delta/count*.85
                wall(m['led'],p0,p1,y0+spandrel+.07,y0+spandrel+.22,-depth+.06)

def roof_details(m,g,y,top,rail=True):
    if g.is_empty:return
    roof(m['roof'],g,y)
    if rail:
        for a,b in edges(g):band(m['steel'],a,b,y+.32,.64,.18)
    c=max(polys(g),key=lambda p:p.area).representative_point();width=min(10,math.sqrt(g.area)*.22)
    h=max(.35,top-y)
    m['roof'].add_box(c.x,y+h*.5,c.y,width,h,width*.75,yaw=.78)
    for z in (-1,1):
        m['steel'].add_box(c.x+width*.08,y+h-.1,c.y+z*width*.22,width*.55,.25,.52,yaw=.78)

def tiered(m,levels,top,style,foundation=None,roof_rail=True):
    if foundation is None:foundation=levels[0][0]
    solid(m['concrete'],m['concrete'],foundation,-3.0,0.)
    prev=None
    for i,(g,y0,y1) in enumerate(levels):
        if prev is not None and prev.area>g.area+.65:
            exposed=prev.difference(g)
            roof(m['roof'],exposed,y0)
            for a,b in edges(prev):
                if exposed.buffer(.08).covers(sh.geometry.Point((a+b)/2)):
                    band(m['steel'],a,b,y0+.46,.15,.18)
        if style.get('masonry'):
            facade(m,g,y0,y1,bay_width=style['bay'],pier=style['pier'],spandrel=style['spandrel'],lobby=i==0,light=i%6==0)
        else:
            floor_curtain(m,g,y0,y1,bay=style['bay'],pier=style['pier'],spandrel=style['spandrel'],depth=style.get('depth',.15),wide=style.get('wide',False),seed=i)
        prev=g
    roof_details(m,levels[-1][0],levels[-1][2],top,rail=roof_rail)

def levels_for(g,n,h,forms=None):
    hts=np.linspace(0,h,n+1);out=[]
    for k,(y0,y1) in enumerate(zip(hts[:-1],hts[1:])):
        shape=g if forms is None else forms(k,y0)
        if shape.is_empty:raise RuntimeError('empty floorplate')
        out.append((shape,y0,y1))
    return out

def tall_millennium(g,h,n):
    m=materials((.27,.46,.61),(.59,.70,.77))
    style=dict(bay=1.68,pier=.12,spandrel=.16,depth=.22,wide=True)
    floor=levels_for(g,n,h-8.4)
    tiered(m,floor,h-7.8,style,roof_rail=False)
    y=h-8.4; p=max(polys(g),key=lambda a:a.area)
    r=np.array(p.exterior.coords[:-1])
    # Gradually rising crystalline crown on the outer curtain wall, visible
    # against the Salesforce Tower from roof park and street photos.
    uv=np.c_[(r[:,0]-r[:,1])/2**.5,(r[:,0]+r[:,1])/2**.5]
    zmin,zmax=np.min(uv[:,1]),np.max(uv[:,1])
    tops=h-5.9+5.9*(uv[:,1]-zmin)/(zmax-zmin)
    for i,a in enumerate(r):
        j=(i+1)%len(r);b=r[j]
        if np.linalg.norm(b-a)<.10:continue
        m['glass'].add_quad(xyz(a,y),xyz(b,y),xyz(b,tops[j]),xyz(a,tops[i]))
        beam(m['steel'],xyz(a,tops[i]),xyz(b,tops[j]),.18,.18)
        beam(m['steel'],xyz(a,y),xyz(a,tops[i]),.18,.18)
    roof(m['roof'],g.buffer(-.3),y)
    return m

def park_tower(g,h,n,enu,parts):
    m=materials((.34,.52,.65),(.74,.80,.83))
    part_rows=[]
    for feat in parts:
        if feat['properties'].get('parentUid')=='way/611390934':
            p=local_geom(sh.geometry.shape(feat['geometry']),enu,.12)
            part_rows.append((p,int(feat['properties']['building:levels'])))
    highest=max(part_rows,key=lambda a:a[1])[0]
    def outline(k,y):
        return sh.union_all([p for p,npart in part_rows if npart>k])
    hts=np.linspace(0,h-1.2,n+1);floor=[]
    # Six double-height loggias on the south/park-facing upper tower are real
    # facade voids, cut in from the eastern corner of the mapped upper volume.
    ru=affinity.rotate(highest,45,origin=(0,0));u0,v0,u1,v1=ru.bounds
    notch=affinity.rotate(box(u1-7.5,v0-1,u1+1,v0+14.5),-45,origin=(0,0))
    terraces=set([25,28,31,34,37,40])
    for k,(y0,y1) in enumerate(zip(hts[:-1],hts[1:])):
        p=outline(k,y0)
        if k in terraces or k-1 in terraces:
            recess=p.intersection(notch)
            if k in terraces:
                roof(m['roof'],recess,y0)
                roof(m['grass'],recess.buffer(-.85),y0+.075)
                for a,b in edges(recess):
                    band(m['steel'],a,b,y0+.92,.12,.12)
                    wall(m['railing'],a,b,y0+.08,y0+.88)
            p=p.difference(notch)
        floor.append((p,y0,y1))
    tiered(m,floor,h,dict(bay=1.78,pier=.075,spandrel=.11,depth=.07),foundation=g)
    return m

def jpmorgan(g,h,n):
    m=materials((.22,.31,.35),(.22,.26,.28))
    style=dict(bay=2.2,pier=.24,spandrel=.48,depth=.30,wide=True)
    levels=levels_for(g,n,h-2.1)
    tiered(m,levels,h,style)
    # Near-black facade, continuous exterior horizontal fins, grid on base.
    for k,(p,y0,y1) in enumerate(levels):
        for a,b in edges(p):
            if k<3 or k>=n-2:
                band(m['dark'],a,b,y0+.62,.18,.54)
    return m

def mission535(g,h,n):
    m=materials((.29,.50,.76),(.48,.58,.68))
    # Delicately faceted blue glass prism, whose two angular roof flaps
    # extend to asymmetric top corners above a recessed plant deck.
    tiered(m,levels_for(g,n,h-4.4),h-3.8,dict(bay=2.2,pier=.06,spandrel=.10,depth=.04),roof_rail=False)
    for a,b in edges(g):
        if np.linalg.norm(b-a)<.25:continue
        ua=(a[0]-a[1])/2**.5;ub=(b[0]-b[1])/2**.5
        ya=h-1.8 if ua<0 else h;yb=h-1.8 if ub<0 else h
        m['glass'].add_quad(xyz(a,h-4.4),xyz(b,h-4.4),xyz(b,yb),xyz(a,ya))
        beam(m['steel'],xyz(a,ya),xyz(b,yb),.11,.14)
    for p in polys(g):
        roof(m['roof'],p.buffer(-.5),h-4.39)
    return m

def second222(g,h,n):
    m=materials((.22,.34,.45),(.40,.47,.52))
    mid=clip_uv(g,-17.8,-24.2,23.0,24.2)
    upper=clip_uv(g,-18.1,-24.2,17.,12.3)
    def form(k,y):
        return g if y<39 else mid if y<69 else upper
    levels=levels_for(g,n,h-2.2,form)
    tiered(m,levels,h,dict(bay=1.95,pier=.13,spandrel=.19,depth=.09,wide=True))
    # Broad accessible terrace at actual upper volume setback.
    terrace=mid.difference(upper)
    for a,b in edges(terrace):
        if np.linalg.norm(b-a)>1.2:
            band(m['steel'],a,b,70.1,.18,.28)
    return m

def fremont199(g,h,n):
    m=materials((.21,.37,.48),(.76,.78,.77),(.94,.93,.87))
    def form(k,y):
        if y<33:return g
        if y<79:return clip_uv(g,-19,-18.5,19,31)
        if y<96:return clip_uv(g,-16.4,-5.3,19,31)
        return clip_uv(g,-16.4,2.2,19,25.)
    levels=levels_for(g,n,h-2.9,form)
    tiered(m,levels,h,dict(masonry=True,bay=2.55,pier=.72,spandrel=.70))
    roofshape=levels[-1][0]
    # Stone frame at the crown, with tall window notches below a light cap.
    for a,b in edges(roofshape):
        d=b-a;length=np.linalg.norm(d)
        if length<.5:continue
        count=max(1,round(length/3.6))
        for k in range(count+1):
            p=a+d*k/count
            beam(m['stone'],xyz(p,h-4.8),xyz(p,h),.55,.65)
        band(m['stone'],a,b,h-.24,.48,.72)
    return m

def second101(g,h,n,enu,records):
    m=materials((.36,.60,.62),(.76,.80,.80),(.82,.79,.72))
    # The real tower complex is split into four OSM polygons. The 99m tag
    # on the street pavilion is incorrect: lidar shows its roof at ~20.3m.
    aux={j:local_geom(records[j][1],enu,.11) for j in ATTACH}
    forms=[(g,h,n),(aux[80296709],99.1,24),(aux[80296716],99.1,24),(aux[80296724],20.3,4)]
    for i,(part,top,count) in enumerate(forms):
        style=dict(bay=2.75,pier=.75,spandrel=.66,masonry=True) if i in (0,2) else dict(bay=2.10,pier=.16,spandrel=.20,depth=.13)
        tiered(m,levels_for(part,count,top-.95),top,style)
        if i==0:
            for a,b in edges(part):
                if np.linalg.norm(b-a)<2:continue
                count2=max(2,round(np.linalg.norm(b-a)/2))
                for k in range(count2):
                    p=a+(b-a)*k/count2
                    beam(m['steel'],xyz(p,h-4),xyz(p,h),.16,.16)
    return m

def beale50(g,h,n):
    m=materials((.40,.45,.48),(.59,.50,.40),(.68,.59,.46))
    # SOM 1967 slab with bronze anodized thin continuous vertical mullions;
    # deliberate pronounced depth and banding from city historic records.
    levels=levels_for(g,n,h-2.0)
    tiered(m,levels,h,dict(bay=1.8,pier=.30,spandrel=.30,depth=.24))
    for a,b in edges(g):
        delta=b-a;length=np.linalg.norm(delta)
        if length<2:continue
        count=max(1,round(length/1.8))
        normal=np.array([-delta[1],delta[0]])/length
        for k in range(count+1):
            p=a+delta*k/count+normal*.055
            beam(m['steel'],xyz(p,5.0),xyz(p,h-1.5),.22,.25)
    return m

def main():
    records=main_shapes()
    parts=json.loads((BASE/'osm/building-parts.geojson').read_text())['features']
    for oid,(slug,h,n) in BUILDINGS.items():
        rec,geo=records[oid];enu=LocalENU(rec['x'],rec['y']);g=local_geom(geo,enu,.10)
        if oid==72963089:m=tall_millennium(g,h,n)
        elif oid==611390934:m=park_tower(g,h,n,enu,parts)
        elif oid==79377216:m=jpmorgan(g,h,n)
        elif oid==127460048:m=mission535(g,h,n)
        elif oid==80296717:m=second222(g,h,n)
        elif oid==192883913:m=fremont199(g,h,n)
        elif oid==80296740:m=second101(g,h,n,enu,records)
        elif oid==256065251:m=beale50(g,h,n)
        print(slug,write_glb(REGION/'landmarks'/f'{slug}.glb',list(m.values()),slug),flush=True)

if __name__=='__main__':main()
