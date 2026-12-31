#!/usr/bin/env python3
"""Milsons Point buildings and Sydney Harbour Bridge in surveyed ENU metres."""
import argparse
import json
import math
import zipfile
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon
from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder,write_glb
from build_sf_golden_gate_south import (pt,quad,material,plain,polygon_rings,roof_cap,skirt,ring_band,edge,facade_quad,face_box,recessed_window,rect_bays,box_roof,rectangle_axes,arch_opening)

ROOT=Path(__file__).resolve().parents[1]
REGION=ROOT/'oceania/australia/new-south-wales/sydney/milsons-point'
RAW=ROOT/'raw-sources/sydney'
LOCAL=RAW/'milsons-point'
REF=REGION/'building/references/model-geometry.json'
BOUNDS=[151.206,-33.8519,151.213,-33.84595]
ORIGIN=((BOUNDS[0]+BOUNDS[2])/2,(BOUNDS[1]+BOUNDS[3])/2)
ENU=LocalENU(*ORIGIN)
WATER=.03
KEYS={
 'crystal-palace':[117759126],
 'luna-park-big-top':[117759128,1272183852],
 'coney-island':[117759132],
 'north-sydney-olympic-pool':[1449615375,47573830,207299875,1464459923,1464459925],
 'seidler-offices':[1304801610,1568513769,146433199],
 'aqualuna':[23271463],
}

def load(p):return json.loads(p.read_text())
def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')


def deck_profile():
    """Published main-span elevation and 1:40 grades, blended to DEM approaches.

    Elevations are engineering and terrain-based approximations, not measured
    Class 17 lidar observations. The same absolute curve is shared city-wide.
    """
    center=-33.85222
    # Conversion along the approximately 28 degree NNE alignment.
    scale=111000/.882
    def central(lat):
        d=(lat-center)*scale;ad=abs(d)
        if ad<=251.5:return 52.-3.14375*(ad/251.5)**2
        return 48.85625-(ad-251.5)*.025
    stations=[{'lat':round(x,7),'altM':round(central(x),3)}
              for x in np.linspace(-33.85675,-33.84770,61)]
    # The end of the engineering span joins a highway viaduct with ground
    # slopes measured by the shared GA bare-earth DEM, rather than extending
    # the historical bridge's 1:40 grade through a modern ramp.
    extensions=[(-33.85910,37.85),(-33.85855,38.45),(-33.85768,39.50),
                (-33.85693,40.15),(-33.84756,41.05),(-33.84715,41.65),
                (-33.84646,42.18),(-33.84619,41.72),(-33.84557,39.60)]
    stations.extend({'lat':x,'altM':y} for x,y in extensions)
    return sorted(stations,key=lambda s:s['lat'])


TRANSITION_CRESTS={
 '64624494':[(-33.8459092,42.7),(-33.8455704,42.93)],
 '322859102':[(-33.8459606,42.6),(-33.8456063,42.81),(-33.8454882,40.25)],
}


def corrected_transitions():
    result=load(RAW/'qa/proposed-transition.json')
    for uid,extra in TRANSITION_CRESTS.items():
        t=result[uid]
        t['samples']=sorted([dict(lat=t['start'][1],altM=t['start'][2]),
                             dict(lat=t['end'][1],altM=t['end'][2])]+
                            [dict(lat=x,altM=y) for x,y in extra],key=lambda a:a['lat'])
        t['source']+=' Local DTM crest samples avoid subgrade clipping while retaining adjacent road junction levels.'
    return result


def prepare():
    import osmium
    grid=RasterGrid(load(LOCAL/'raster/ground.json'))
    with zipfile.ZipFile(LOCAL/'osm/milsons-point.zip') as z:
        f=json.loads(z.read('milsons-point/building.geojson'))['features']
    features={int(x['properties']['osm_id']):x for x in f if x['properties'].get('osm_id')}
    records={}
    for key,ids in KEYS.items():
        group=[features[i] for i in ids]
        lon=float(np.mean([b['properties']['centroidLon'] for b in group]))
        lat=float(np.mean([b['properties']['centroidLat'] for b in group]))
        ax,az=ENU.to_xz(lon,lat)
        base=float(grid.sample(lon,lat))
        # The cliffside Seidler complex uses individual local ground pads.
        if key=='seidler-offices':
            base=min(grid.sample(b['properties']['centroidLon'],b['properties']['centroidLat']) for b in group)
        if key=='north-sydney-olympic-pool':
            base=min(grid.sample(b['properties']['centroidLon'],b['properties']['centroidLat']) for b in group)
        parts=[]
        for b in group:
            g=b['geometry'];assert g['type']=='Polygon'
            c=b['properties'];rr=[]
            for r in g['coordinates']:
                rr.append([[round(ENU.to_xz(x,y)[0]-ax,4),round(ENU.to_xz(x,y)[1]-az,4),
                            round(grid.sample(x,y)-base,3)] for x,y in r[:-1]])
            parts.append(dict(uid=int(c['osm_id']),name=c.get('name'),rings=rr,
                              localBaseM=round(grid.sample(c['centroidLon'],c['centroidLat'])-base,3)))
        records[key]=dict(lon=lon,lat=lat,baseAltM=round(base,3),parts=parts)
    roads={};pylons={}
    class Bridge(osmium.SimpleHandler):
        def way(self,w):
            if w.id in (156584774,382401361):
                coords=[[n.lon,n.lat] for n in w.nodes if n.location.valid()]
                poly=Polygon(coords);c=poly.centroid
                pylons[str(w.id)]={'lon':c.x,'lat':c.y,'points':coords}
            if w.tags.get('bridge:name')=='Sydney Harbour Bridge':
                coords=[[n.lon,n.lat] for n in w.nodes if n.location.valid()]
                if len(coords)>1:
                    roads[str(w.id)]=dict(name=w.tags.get('name',''),highway=w.tags.get('highway',''),
                                          railway=w.tags.get('railway',''),lanes=w.tags.get('lanes',''),
                                          points=coords)
    Bridge().apply_file(str(RAW/'planning/syd.osm.pbf'),locations=True,idx='flex_mem')
    bridge=dict(lon=pylons['156584774']['lon'],lat=pylons['156584774']['lat'],baseAltM=WATER,
                pylons=pylons,roadWays=roads,profile=deck_profile(),transitions=corrected_transitions())
    write(REF,dict(bounds=BOUNDS,coordinateSystem='ENU Y-up metres; approximate AHD71',buildings=records,bridge=bridge,sourceLicense='ODbL-1.0; GA elevation CC BY 4.0; official bridge engineering dimensions'))
    write(RAW/'metro/bridge-road-decks.json',bridge_decks(bridge))


def bridge_decks(bridge):
    samples=bridge['profile']
    x=[s['lat'] for s in samples];y=[s['altM'] for s in samples]
    result={}
    source='Engineers Australia Sydney Harbour Bridge 1932 170 ft roadway elevation, historical 1:40 approaches, Geoscience Australia shared bare-earth terrain at end transitions; approximate AHD71'
    for uid,w in bridge['roadWays'].items():
        if w['highway'] not in ('motorway','trunk','primary','secondary','tertiary'):continue
        coords=sorted(w['points'],key=lambda p:p[1]);a,b=coords[0],coords[-1]
        result[uid]=dict(source=source,start=[*a,float(np.interp(a[1],x,y))],
                         end=[*b,float(np.interp(b[1],x,y))],samples=samples)
    result.update(bridge.get("transitions",{}))
    return result


def palette():
    return {
        'cream':material('mat_stone_travertine_warm',(.86,.78,.56),metallic=.02),
        'white':material('mat_concrete_architectural',(.90,.89,.80),metallic=.01),
        'gold':plain('heritage_yellow_paint',(.88,.58,.105),metallic=.02,roughness=.77),
        'orange':plain('heritage_tangerine_paint',(.83,.26,.075),metallic=.02,roughness=.75),
        'red':plain('heritage_red_paint',(.61,.082,.04),metallic=.02,roughness=.75),
        'brick':material('mat_facade_residential_warm',(.74,.45,.29),metallic=.02),
        'roof':material('mat_concrete_architectural',(.40,.42,.40),metallic=.01),
        'gray':material('mat_concrete_architectural',(.59,.59,.56),metallic=.02),
        'dark':plain('deep_shadow_frame',(.065,.075,.09),metallic=.03,roughness=.69),
        'metal':material('mat_metal_anodized_silver',(.58,.62,.64),metallic=.26,roughness=.64),
        'glass':material('mat_glass_clear_structural',(.75,.94,1.),emissive=(.05,.09,.12),metallic=.14,roughness=.6),
        'rail':material('mat_glass_clear_structural',(.65,.90,.94),emissive=(.035,.06,.07),metallic=.1,roughness=.55,double_sided=True),
        'warm':material('mat_led_accent_secondary',(.95,.74,.35),emissive=(.36,.19,.04)),
        'water':plain('pool_turquoise_water',(.05,.50,.57),metallic=.15,roughness=.17),
        'lane':plain('pool_lane_tile',(.025,.10,.18),metallic=.01,roughness=.8),
    }


def rings_for(part):
    r=polygon_rings(part)
    # Input retains per-vertex ground elevations; discard only very short
    # adjacent segments that would make redundant tiny facade bays.
    return r


def wide_edges(r):
    return [(a,b) for a,b in zip(r,np.roll(r,-1,axis=0)) if np.linalg.norm(a[:2]-b[:2])>.10]


def facing_box(m,a,u,n,x,y,w,h,d,offset=.04):
    face_box(m,a,u,n,x,y,w,h,d,offset)


def pointed_window(m,a,b,y0,y1,count):
    a,u,n,L=edge(a,b)
    if L<1.7:
        facade_quad(m['cream'],a,u,n,0,L,y0,y1);return
    for j in range(count):
        x0=j*L/count;x1=(j+1)*L/count;w=(x1-x0)*.67
        left=(x0+x1-w)/2;right=left+w;mid=(left+right)/2
        bot=y0+.65;spring=y0+(y1-y0)*.58;peak=y1-.48
        for span in [(x0,left,y0,y1),(right,x1,y0,y1),(left,right,y0,bot)]:
            facade_quad(m['cream'],a,u,n,*span)
        def at(x,y,d=0):
            p=a+x*u+n*d;return pt(p[0],y,p[1])
        xs=np.linspace(left,right,13)
        heights=spring+(peak-spring)*(1-np.abs((xs-mid)/(w/2))**1.7)
        for q in range(len(xs)-1):
            l,r=xs[q:q+2];h0,h1=heights[q:q+2]
            quad(m['cream'],at(l,h0),at(r,h1),at(r,y1),at(l,y1))
            quad(m['glass'],at(l,bot,-.25),at(r,bot,-.25),at(r,h1,-.25),at(l,h0,-.25))
            quad(m['cream'],at(l,h0),at(r,h1),at(r,h1,-.25),at(l,h0,-.25))
            # Golden masonry moulding follows the actual pointed opening.
            quad(m['gold'],at(l,h0,.04),at(r,h1,.04),at(r,h1+.12,.04),at(l,h0+.12,.04))
        for x in (left,right):
            quad(m['cream'],at(x,bot),at(x,spring),at(x,spring,-.25),at(x,bot,-.25))
            facing_box(m['gold'],a,u,n,x,(bot+spring)/2,.17,spring-bot,.15,.045)
        facing_box(m['red'],a,u,n,mid,(bot+peak)/2,.08,peak-bot,.11,-.18)
        facing_box(m['metal'],a,u,n,mid,spring-.08,w,.07,.11,-.18)
        facing_box(m['gold'],a,u,n,mid,bot-.03,w+.24,.16,.24,.07)


def turret(m,x,z,base,r=1.1,height=4.):
    m['cream'].add_cylinder(x,base,z,r,r*.89,height*.57,segments=12,cap_bottom=True)
    m['gold'].add_cylinder(x,base+height*.51,z,r*1.08,r*1.08,.22,segments=12)
    m['red'].add_cylinder(x,base+height*.57,z,r*1.06,.06,height*.43,segments=12,cap_bottom=True)
    m['gold'].add_cylinder(x,base+height,z,.075,.012,.36,segments=8)


def hip_roof(m,r,y0,ridge_height,inset=.45):
    o,u,v=rectangle_axes(r)
    uv=np.column_stack(((r[:,:2]-o)@u,(r[:,:2]-o)@v))
    lo=uv.min(0)+inset;hi=uv.max(0)-inset
    if min(hi-lo)<1:return
    def P(s,t,y):
        xy=o+s*u+t*v;return pt(xy[0],y,xy[1])
    l,rgt=lo[0],hi[0];a,b=lo[1],hi[1];mid=(a+b)/2
    rr=min((b-a)*.45,(rgt-l)*.26)
    q=[P(l,a,y0),P(rgt,a,y0),P(rgt,b,y0),P(l,b,y0)]
    p0=P(l+rr,mid,y0+ridge_height);p1=P(rgt-rr,mid,y0+ridge_height)
    quad(m,q[0],p0,p1,q[1]);quad(m,q[2],p1,p0,q[3])
    for p in ((q[3],q[0],p0),(q[1],q[2],p1)):
        a=np.array(p)
        if np.cross(a[1]-a[0],a[2]-a[0])[1]<0:a=a[::-1]
        m.add_mesh(a,np.array([0,1,2]))


def crystal(data):
    m=palette()
    r=rings_for(data['parts'][0]);base=0.
    skirt(m['cream'],r,base);ring_band(m['cream'],r,base,1.0)
    for a,b in wide_edges(r[0]):
        length=np.linalg.norm(b[:2]-a[:2]);count=max(1,round(length/4.5))
        pointed_window(m,a,b,1.,6.9,count)
        aa,u,n,L=edge(a,b)
        for j in range(count+1):
            face_box(m['gold'],aa,u,n,j*L/count,4.06,.28,6.2,.30,.10)
    ring_band(m['gold'],r,6.9,7.2);ring_band(m['cream'],r,7.2,8.5);ring_band(m['gold'],r,8.5,8.72)
    roof_cap(m['roof'],r,8.5);hip_roof(m['roof'],r[0],8.42,4.1,1.1)
    # Crenellated perimeter and contrasting red conical roof turrets.
    for a,b in wide_edges(r[0]):
        aa,u,n,L=edge(a,b)
        for x in np.arange(.6,L-.28,1.6):
            face_box(m['cream'],aa,u,n,x,8.99,.80,.55,.40,.02)
        if L>8:
            for x in [0,L*.5]:
                c=aa+u*x
                turret(m,c[0],c[1],7.95,.89,3.8)
    return list(m.values())


def barrel_roof(m,r,y0,rise):
    from shapely.geometry import box
    from shapely import affinity
    poly=Polygon(r[:,:2]);o,u,v=rectangle_axes(r)
    points=np.array(poly.exterior.coords);local=np.column_stack(((points-o)@u,(points-o)@v));q=Polygon(local)
    minx,minz,maxx,maxz=q.bounds
    side=(maxz-minz)/2;mid=(maxz+minz)/2
    def h(z):return y0+rise*math.sqrt(max(0.,1-((z-mid)/max(side,.1))**2))
    for z0,z1 in zip(np.linspace(minz,maxz,19)[:-1],np.linspace(minz,maxz,19)[1:]):
        poly2=q.intersection(box(minx-1,z0,maxx+1,z1))
        for k in ([poly2] if poly2.geom_type=='Polygon' else getattr(poly2,'geoms',[])):
            if k.geom_type!='Polygon' or k.area<.01:continue
            from shapely import constrained_delaunay_triangles
            for t in constrained_delaunay_triangles(k).geoms:
                pp=np.array(t.exterior.coords[:3]);xz=o+pp[:,0,None]*u+pp[:,1,None]*v
                x=np.column_stack((xz[:,0],[h(z) for z in pp[:,1]],xz[:,1]))
                if np.cross(x[1]-x[0],x[2]-x[0])[1]<0:x=x[::-1]
                m.add_mesh(x,np.array([0,1,2]))
    # End gables close the roof perimeter, retaining the footprint.
    for a,b in wide_edges(r):
        aa=(a[:2]-o)@v;bb=(b[:2]-o)@v
        ha,hb=h(aa),h(bb)
        if max(ha,hb)>y0+.03:
            if min(ha,hb)>y0+.03:quad(m,pt(a[0],y0,a[1]),pt(b[0],y0,b[1]),pt(b[0],hb,b[1]),pt(a[0],ha,a[1]))
            else:
                p0=pt(a[0],y0,a[1]);p1=pt(b[0],y0,b[1]);p2=pt(b[0],hb,b[1]) if hb>ha else pt(a[0],ha,a[1]);m.add_mesh(np.array([p0,p1,p2]),np.array([0,1,2]))


def bigtop(data):
    m=palette()
    for j,part in enumerate(data['parts']):
        r=rings_for(part);y=part['localBaseM'];skirt(m['gold'],r,y)
        eave=y+(8.2 if j==0 else 6.2)
        for a,b in wide_edges(r[0]):
            aa,u,n,L=edge(a,b)
            if L<1.5:
                facade_quad(m['gold'],aa,u,n,0,L,y,eave);continue
            bays=max(1,round(L/4.0))
            for i in range(bays):
                l=i*L/bays;rr=(i+1)*L/bays;w=rr-l;middle=(rr+l)/2
                facade_quad(m['red'],aa,u,n,l,rr,y+.45,y+1.0)
                facade_quad(m['gold'],aa,u,n,l,rr,eave-2.5,eave)
                facade_quad(m['dark'],aa,u,n,l,l+.22,y+1,eave-2.5)
                facade_quad(m['dark'],aa,u,n,rr-.22,rr,y+1,eave-2.5)
                recessed_window(m['red'],m['glass'],m['metal'],aa,u,n,l+.22,rr-.22,y+1.0,eave-2.5,.18,2)
                # Alternating scalloped awning edges are three-dimensional.
                c=aa+u*middle+n*.90
                awning=m['red'] if i%2==0 else m['gold']
                face_box(awning,aa,u,n,middle,eave-2.32,w-.04,.18,1.8,.90)
                face_box(awning,aa,u,n,middle,eave-2.59,w-.08,.36,.16,1.73)
                face_box(m['warm'],aa,u,n,middle,eave-2.79,w*.65,.07,.12,1.77)
        ring_band(m['white'],r,eave-.24,eave+.20)
        barrel_roof(m['roof'],r[0],eave+.20,4.1 if j==0 else 2.7)
    return list(m.values())


def coney(data):
    m=palette();r=rings_for(data['parts'][0])
    skirt(m['cream'],r,0.)
    for a,b in wide_edges(r[0]):
        L=np.linalg.norm(b[:2]-a[:2]);rect_bays(m['orange'],m['glass'],m['gold'],a,b,.1,6.8,2,3.4,.60,.26)
    ring_band(m['gold'],r,6.8,7.05);ring_band(m['cream'],r,7.05,7.6)
    roof_cap(m['roof'],r,7.6);hip_roof(m['roof'],r[0],7.53,3.2,.8)
    # The actual amusement entrance is the short south-facing gable.
    a,b=max(wide_edges(r[0]),key=lambda e: ((e[0][1]+e[1][1])*.5) if np.linalg.norm(e[1][:2]-e[0][:2])>9 else -1e9)
    aa,u,n,L=edge(a,b);middle=L/2
    facing_box(m['orange'],aa,u,n,middle,7.2,min(13.,L*.83),4.6,1.2,.65)
    for z in (-1,1):
        c=aa+u*(middle+z*min(5.,L*.40))+n*.65
        m['cream'].add_box(c[0],6.65,c[1],2.1,12.8,2.15,yaw=math.atan2(u[1],u[0]),cap_bottom=True)
        for yy,width in [(10.,2.45),(11.6,2.15),(13.1,1.65),(14.0,1.30)]:
            m['gold'].add_box(c[0],yy,c[1],width,.22,width,yaw=math.atan2(u[1],u[0]))
        m['red'].add_cylinder(c[0],13.8,c[1],.77,.24,2.25,segments=12)
        m['gold'].add_cylinder(c[0],16.05,c[1],.24,.015,.65,segments=10)
    p=aa+middle*u+n*.55
    m['red'].add_cylinder(p[0],8.8,p[1],2.3,1.20,1.85,segments=24)
    m['cream'].add_cylinder(p[0],10.65,p[1],1.2,.06,1.65,segments=24)
    # Illuminated historic arch and shallow central entrance marquee.
    for z in np.linspace(-1,1,13):
        x=middle+z*min(3.8,L*.29);y=4.1+math.sqrt(max(0.,1-z*z))*2.4
        face_box(m['gold'],aa,u,n,x,y,.45,.42,.35,1.30)
        face_box(m['warm'],aa,u,n,x,y,.14,.14,.14,1.55)
    facing_box(m['red'],aa,u,n,middle,7.0,min(7.5,L*.58),.79,.25,1.35)
    return list(m.values())


def pool(data):
    m=palette()
    # 2026 pool complex: new white glazed facility, old brick seawall, and
    # outdoor spectator bank. Existing historical open pool is mapped separately.
    for part in data['parts']:
        r=rings_for(part);y=part['localBaseM'];skirt(m['gray'],r,y)
        tag=part['uid']
        if tag==47573830:
            o,u,v=rectangle_axes(r[0]);uv=np.column_stack(((r[0][:,:2]-o)@u,(r[0][:,:2]-o)@v))
            lo=uv.min(0);hi=uv.max(0)
            for i in range(10):
                q=o+u*(lo[0]+hi[0])/2+v*(lo[1]+(i+.5)*(hi[1]-lo[1])/10)
                m['white'].add_box(q[0],y+i*.29+.14,q[1],hi[0]-lo[0],.29+(i*.29),max(.35,(hi[1]-lo[1])/10),yaw=math.atan2(u[1],u[0]))
            continue
        h=8.0 if tag==1449615375 else 4.5 if tag==207299875 else 3.3
        for a,b in wide_edges(r[0]):
            rect_bays(m['white'] if tag==1449615375 else m['cream'],m['glass'],m['metal'],a,b,y,y+h,2 if h>6 else 1,2.7,.55,.27)
            aa,u,n,L=edge(a,b)
            if tag==1449615375:
                for x in np.arange(.25,L,.75):
                    face_box(m['white'],aa,u,n,x,y+h-1.2,.25,1.85,.22,.15)
        box_roof(m['white'],r,y+h-.1,y+h+.2,.13)
    enu=LocalENU(data['lon'],data['lat'])
    coords=[(151.2110388,-33.849036),(151.2108537,-33.849172),(151.2112129,-33.8495092),(151.211398,-33.8493732)]
    xy=np.array([enu.to_xz(*p) for p in coords]);rr=np.column_stack((xy,np.zeros(len(xy))))
    if Polygon(xy).exterior.is_ccw:rr=rr[::-1]
    water_y=.45;roof_cap(m['water'],[rr],water_y)
    ring_band(m['white'],[rr],water_y-.65,water_y+.15)
    o,u,v=rectangle_axes(rr);proj=np.column_stack(((xy-o)@u,(xy-o)@v));lo=proj.min(0);hi=proj.max(0)
    for i in range(1,8):
        q=o+u*(lo[0]+hi[0])/2+v*(lo[1]+i*(hi[1]-lo[1])/8)
        m['lane'].add_box(q[0],water_y+.016,q[1],hi[0]-lo[0]-1.4,.022,.065,yaw=math.atan2(u[1],u[0]))
    # Low pale coping and historic street-entry brick walls.
    for a,b in wide_edges(rr):
        aa,u,n,L=edge(a,b)
        face_box(m['white'],aa,u,n,L/2,water_y+.16,L,.23,.55,.23)
    return list(m.values())


def seidler(data):
    m=palette()
    for j,part in enumerate(data['parts']):
        r=rings_for(part);y=part['localBaseM'];skirt(m['gray'],r,y)
        h=19.5 if j==0 else 23.0 if j==1 else 19.0
        floors=6 if j!=1 else 7
        for k in range(floors):
            lo=y+h*k/floors;hi=y+h*(k+1)/floors
            for a,b in wide_edges(r[0]):
                aa,u,n,L=edge(a,b);nb=max(1,round(L/2.65))
                facade_quad(m['glass'],aa,u,n,0,L,lo+.32,hi-.2,-.34)
                face_box(m['white'],aa,u,n,L/2,lo+.18,L,.34,.78,.12)
                for j2 in range(nb+1):
                    x=j2*L/nb
                    face_box(m['white'],aa,u,n,x,(lo+hi)/2,.22,hi-lo,.90,.08)
                if j!=0:
                    face_box(m['gray'],aa,u,n,L/2,hi-.20,L,.21,.24,-.10)
            roof_cap(m['gray'],r,hi)
        box_roof(m['white'],r,y+h-.13,y+h+.27,.22)
    return list(m.values())


def aqualuna(data):
    m=palette()
    r=rings_for(data['parts'][0]);skirt(m['gray'],r,0.)
    floors=8;h=27.8
    for k in range(floors):
        lo=k*h/floors;hi=(k+1)*h/floors
        for a,b in wide_edges(r[0]):
            aa,u,n,L=edge(a,b);nb=max(1,round(L/2.8))
            facade_quad(m['glass'],aa,u,n,0,L,lo+.36,hi-.18,-.48)
            for z in range(nb+1):
                face_box(m['dark'],aa,u,n,L*z/nb,(lo+hi)/2,.105,hi-lo-.35,.22,-.33)
            # Continuous wave-shaped balcony slabs, separate cap and railing.
            xs=np.linspace(0,L,max(5,round(L/1.4))+1)
            depths=1.12+.60*np.sin(xs/L*2*math.pi+.29*k)
            for j in range(len(xs)-1):
                x0,x1=xs[j:j+2];p=aa+u*x0;q=aa+u*x1
                g=p+n*depths[j];g2=q+n*depths[j+1]
                quad(m['gray'],pt(p[0],lo+.24,p[1]),pt(g[0],lo+.24,g[1]),pt(g2[0],lo+.24,g2[1]),pt(q[0],lo+.24,q[1]))
                quad(m['dark'],pt(g[0],lo-.08,g[1]),pt(g2[0],lo-.08,g2[1]),pt(g2[0],lo+.24,g2[1]),pt(g[0],lo+.24,g[1]))
                if k>0:quad(m['rail'],pt(g[0],lo+.25,g[1]),pt(g2[0],lo+.25,g2[1]),pt(g2[0],lo+1.27,g2[1]),pt(g[0],lo+1.27,g[1]))
        roof_cap(m['roof'],r,hi)
    box_roof(m['dark'],r,h-.15,h+.12,.43)
    return list(m.values())


def harbour_bridge(data):
    from build_san_francisco_salesforce_core import beam
    from build_sf_golden_gate_south import compact_bridge_glb
    m={
      'steel':plain('Sydney_bridge_dark_gray_paint',(.21,.225,.23),metallic=.06,roughness=.76),
      'edge':plain('Sydney_bridge_gray_member_edge',(.28,.29,.285),metallic=.06,roughness=.72),
      'dark':plain('Bridge_black_painted_recesses',(.082,.09,.091),metallic=.05,roughness=.76),
      'stone':material('mat_stone_granite_plaza',(.61,.57,.49),metallic=.02,roughness=.83),
      'course':material('mat_concrete_architectural',(.64,.60,.53),metallic=.01,roughness=.8),
      'road':plain('Sydney_bridge_asphalt',(.087,.09,.087),metallic=.02,roughness=.9),
      'walk':material('mat_stone_granite_plaza',(.66,.66,.62),metallic=.02),
      'rail':plain('Steel_rail_track',(.37,.38,.36),metallic=.44,roughness=.61),
      'line':plain('White_road_marking',(.85,.85,.79),metallic=.01,roughness=.9),
      'amber':material('mat_led_accent_secondary',(.96,.77,.42),emissive=(.49,.28,.08)),
      'red':plain('Navigation_obstruction_red',(1.,.07,.025),emissive=(1.,.03,.009)),
      'blue':plain('Vivid_blue_light',(.12,.26,.80),emissive=(.06,.1,.39)),
    }
    enu=LocalENU(data['lon'],data['lat']);south=data['pylons']['382401361']
    v=np.array(enu.to_xz(south['lon'],south['lat']));half=np.linalg.norm(v)/2
    u=-v/(2*half);n=np.array([-u[1],u[0]]);origin=v/2
    xx=[s['lat'] for s in data['profile']];yy=[s['altM'] for s in data['profile']]
    ways=[data['roadWays'][k] for k in ('171978153','388949144')]
    lines=[]
    for w in ways:
        xz=np.array([enu.to_xz(*q) for q in w['points']]);local=xz-origin
        ss=local@u;tt=local@n;order=np.argsort(ss);lines.append((ss[order],tt[order]))
    def offset(s):
        raw=np.mean([np.interp(s,p,q) for p,q in lines]);base=np.mean([np.interp(0,p,q) for p,q in lines])
        weight=np.clip((abs(s)-250)/65,0,1)
        return (raw-base)*weight
    def xz(s,t=0.):return origin+s*u+(t+offset(s))*n
    def p(s,y,t=0.):
        q=xz(s,t);return pt(q[0],y-WATER,q[1])
    def lat(s):return data['lat']-xz(s)[1]/enu.m_per_lat
    def deck(s):return float(np.interp(lat(s),xx,yy))
    def member(mat,a,b,w,d=None):beam(mat,a,b,w,d)
    # Exact published 503m two-hinge arch, 28 panels; 57m deep at the
    # ends and 18m at the crown. Both trusses retain original silhouette.
    S=np.linspace(-251.5,251.5,29)
    def lower(s):return 116.-109.0*(s/251.5)**2
    def upper(s):return 134.-70.0*(s/251.5)**2
    for t in (-20.0,20.0):
        for i,(s0,s1) in enumerate(zip(S[:-1],S[1:])):
            for f,w,d in ((upper,1.95,1.72),(lower,2.15,1.85)):
                member(m['steel'],p(s0,f(s0),t),p(s1,f(s1),t),w,d)
                # Visible edge flanges run the length of the riveted box chords.
                member(m['edge'],p(s0,f(s0)+.72,t-.77),p(s1,f(s1)+.72,t-.77),.19,.22)
                member(m['edge'],p(s0,f(s0)+.72,t+.77),p(s1,f(s1)+.72,t+.77),.19,.22)
            member(m['steel'],p(s0,lower(s0),t),p(s0,upper(s0),t),1.15,1.05)
            if i<14:member(m['steel'],p(s0,upper(s0),t),p(s1,lower(s1),t),1.35,1.15)
            else:member(m['steel'],p(s0,lower(s0),t),p(s1,upper(s1),t),1.35,1.15)
            # Gusset plate and representative riveted row at arch nodes.
            for y in (lower(s0),upper(s0)):
                q=p(s0,y,t);m['edge'].add_box(q[0],q[1],q[2],2.5,.82,2.65,yaw=math.atan2(u[1],u[0]))
                for j in (-.56,.56):
                    q=p(s0+j,y+.4,t);m['steel'].add_cylinder(q[0],q[1],q[2],.13,.13,.10,segments=6)
            if lower(s0)>deck(s0)+1.2:
                for dt in (-.35,.35):member(m['steel'],p(s0,lower(s0),t+dt),p(s0,deck(s0)-1.35,t+dt),.32,.38)
                member(m['edge'],p(s0,deck(s0)+.35,t-.75),p(s0,deck(s0)+.35,t+.75),.44,.40)
        member(m['steel'],p(S[-1],lower(S[-1]),t),p(S[-1],upper(S[-1]),t),1.3,1.15)
    # Transverse cross-bracing binds both arch planes and their deck girders.
    for i,s in enumerate(S):
        member(m['steel'],p(s,upper(s),-20),p(s,upper(s),20),1.15,.9)
        member(m['steel'],p(s,lower(s),-20),p(s,lower(s),20),.76,.65)
        if i+1<len(S):
            s1=S[i+1]
            member(m['steel'],p(s,upper(s),-20),p(s1,upper(s1),20),.66,.61)
            member(m['steel'],p(s,upper(s),20),p(s1,upper(s1),-20),.66,.61)
            member(m['edge'],p(s,lower(s),-20),p(s1,lower(s1),20),.44,.43)
        member(m['steel'],p(s,deck(s)-2.65,-24),p(s,deck(s)-2.65,24),.92,1.05)
    # Central deck and five steel approach spans on each shore. Their
    # pavement follows the single shared profile and actual approach curvature.
    stations=np.linspace(-574.5,574.5,230)
    for s0,s1 in zip(stations[:-1],stations[1:]):
        y0=deck(s0);y1=deck(s1)
        quad(m['road'],p(s0,y0-.15,-24.5),p(s0,y0-.15,24.5),p(s1,y1-.15,24.5),p(s1,y1-.15,-24.5))
        for t in (-24.5,24.5):
            quad(m['steel'],p(s0,y0-2.8,t),p(s1,y1-2.8,t),p(s1,y1-.15,t),p(s0,y0-.15,t))
            member(m['steel'],p(s0,y0-2.6,t),p(s1,y1-2.6,t),.48,.56)
            member(m['steel'],p(s0,y0-.52,t),p(s1,y1-.52,t),.42,.43)
            member(m['steel'],p(s0,y0-2.52,t),p(s1,y1-.45,t),.33,.34)
            member(m['edge'],p(s0,y0+1.12,t),p(s1,y1+1.12,t),.15,.13)
            member(m['edge'],p(s0,y0+.55,t),p(s1,y1+.55,t),.10,.09)
            for j in range(5):
                s=s0+(s1-s0)*j/5;member(m['edge'],p(s,deck(s),t),p(s,deck(s)+1.12,t),.07,.08)
        for t in (-22.7,22.7):
            quad(m['walk'],p(s0,y0+.13,t-1.45),p(s0,y0+.13,t+1.45),p(s1,y1+.13,t+1.45),p(s1,y1+.13,t-1.45))
        for t in (-18.6,-17.16,-14.6,-13.16):
            member(m['rail'],p(s0,y0+.13,t),p(s1,y1+.13,t),.105,.13)
        for t in (-10.6,7.7,13.8):
            member(m['line'],p(s0,y0-.13,t),p(s1,y1-.13,t),.11,.013)
        if int(abs(s0)/5)%3==0:
            for t in (-7.1,-3.6,-.1,3.4,17.4):
                member(m['line'],p(s0,y0-.12,t),p(s0+2.,deck(s0+2.)-.12,t),.1,.012)
    for s in np.arange(-574.,575,2.7):
        for t in (-17.88,-13.88):member(m['dark'],p(s,deck(s)+.02,t-1.16),p(s,deck(s)+.02,t+1.16),.26,.14)
    # Cross-bents and steel truss approaches join the original tower axes.
    ground=RasterGrid(load(LOCAL/'raster/ground.json'))
    for s in np.r_[np.linspace(-553,-329,5),np.linspace(329,553,5)]:
        yd=deck(s)
        q=xz(s);lon=data['lon']+q[0]/enu.m_per_lon;la=data['lat']-q[1]/enu.m_per_lat
        g=max(WATER-2.6,ground.sample(lon,la)-2.6)
        if g>=yd-4.0:continue
        for t in (-18,18):
            q=p(s,(g+yd-3.4)/2,t);m['stone'].add_box(q[0],q[1],q[2],6.1,yd-3.4-g,7.6,yaw=math.atan2(u[1],u[0]),cap_bottom=True)
        member(m['stone'],p(s,yd-4.0,-24),p(s,yd-4.,24),3.2,3.6)
        for t in (-23.,23.):
            member(m['steel'],p(s-25.,deck(s-25)-.7,t),p(s,yd-4.8,t),.88,.83)
            member(m['steel'],p(s,yd-4.8,t),p(s+25.,deck(s+25)-.7,t),.88,.83)
    # Four 89m granite-faced pylons: the walkway holes are physical voids,
    # in a layered masonry tower rather than an opaque concrete block.
    yaw=math.atan2(u[1],u[0])
    def cube(mat,s,y,t,ds,dy,dt):
        q=p(s,y,t);mat.add_box(q[0],q[1],q[2],ds,dy,dt,yaw=yaw,cap_bottom=True)
    for sgn in (-1,1):
        s=sgn*half
        for t in (-23.0,23.0):
            yd=deck(s);g=-2.6
            cube(m['stone'],s,(g+yd)/2,t,26.,yd-g,18.9)
            # Side masonry towers separated by a real axial walking portal.
            for side in (-1,1):
                cube(m['stone'],s,yd+4.7,t+side*6.8,24.,9.4,7.0)
            cube(m['stone'],s,yd+10.45,t,24.,2.1,18.4)
            # The masonry aperture has a true semicircular crown and deep
            # vaulted soffit, visible in the walkway photograph.
            rr=3.30;spring=yd+5.55
            ts=np.linspace(-rr,rr,17);ys=spring+np.sqrt(np.maximum(0,rr*rr-ts*ts))
            for i in range(len(ts)-1):
                t0,t1=ts[i:i+2];y0,y1=ys[i:i+2]
                for sg in (-1,1):
                    ps=s+sg*12.04
                    vv=[p(ps,y0,t+t0),p(ps,y1,t+t1),p(ps,yd+9.4,t+t1),p(ps,yd+9.4,t+t0)]
                    if sg<0:vv=vv[::-1]
                    quad(m['stone'],*vv)
                quad(m['stone'],p(s-12.02,y0,t+t0),p(s+12.02,y0,t+t0),p(s+12.02,y1,t+t1),p(s-12.02,y1,t+t1))
            caps=np.linspace(yd+11.5,83.4,5)
            for i,(y0,y1) in enumerate(zip(caps[:-1],caps[1:])):
                cube(m['stone'],s,(y0+y1)/2,t,21.6-i*.18,y1-y0,17.-i*.17)
            for y,ds,dt in ((83.4,22.4,17.8),(85.4,21.6,17.0),(87.1,19.8,15.8),(88.6,18.9,15.0)):
                cube(m['course'],s,y,t,ds,.74,dt)
            for y in np.arange(7.,yd-1.0,3.0):
                cube(m['course'],s,y,t,26.12,.085,19.03)
            for y in np.arange(yd+12.7,82.1,2.2):
                cube(m['course'],s,y,t,21.24,.075,16.64)
            for sg in (-1,1):
                for k in (-1,0,1):
                    cube(m['dark'],s+sg*10.6,77.3,t+k*3.,.15,4.6,1.18)
            # Accent floodlight positions on both engineering pylons.
            for side in (-1,1):
                cube(m['amber'],s+side*10.0,yd+12.,t,1.5,.23,.25)
    # Daily practical street lights and a separate simulated Vivid accent.
    for s in np.arange(-520,521,24.):
        for t in (-10.5,10.1):
            member(m['steel'],p(s,deck(s),t),p(s,deck(s)+6.2,t),.17,.17)
            member(m['steel'],p(s,deck(s)+6.15,t),p(s,deck(s)+6.15,t+1.8),.12,.12)
            member(m['amber'],p(s-.32,deck(s)+6.06,t+1.8),p(s+.32,deck(s)+6.06,t+1.8),.21,.12)
    for i,(s,s1) in enumerate(zip(S[:-1],S[1:])):
        for t in (-20.9,20.9):
            member(m['blue'],p(s-.30,upper(s)+.18,t),p(s+.30,upper(s)+.18,t),.19,.13)
            member(m['blue'],p(s,upper(s)-.55,t),p(s1,upper(s1)-.55,t),.15,.15)
    for s0,s1 in zip(stations[:-1],stations[1:]):
        for t in (-24.25,24.25):
            member(m['amber'],p(s0,deck(s0)-.32,t),p(s1,deck(s1)-.32,t),.055,.055)
    member(m['red'],p(0,134.,0),p(0,135.6,0),.18,.18)
    return list(m.values())


GENERATORS={
 'crystal-palace':crystal,'luna-park-big-top':bigtop,'coney-island':coney,
 'north-sydney-olympic-pool':pool,'seidler-offices':seidler,'aqualuna':aqualuna,
}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--prepare',action='store_true');parser.add_argument('--only',choices=[*GENERATORS,'sydney-harbour-bridge'])
    args=parser.parse_args()
    if args.prepare:prepare()
    d=load(REF)
    write(RAW/'metro/bridge-road-decks.json',bridge_decks(d['bridge']))
    for k,fn in GENERATORS.items():
        if args.only and args.only!=k:continue
        print(k,write_glb(REGION/'landmarks'/f'{k}.glb',fn(d['buildings'][k]),scene_name=k),flush=True)
    if not args.only or args.only=='sydney-harbour-bridge':
        from build_sf_golden_gate_south import compact_bridge_glb
        dest=REGION/'landmarks/sydney-harbour-bridge.glb'
        stats=write_glb(dest,harbour_bridge(d['bridge']),scene_name='sydney-harbour-bridge')
        stats['bytes']=compact_bridge_glb(dest);print('sydney-harbour-bridge',stats,flush=True)


if __name__=='__main__':main()
