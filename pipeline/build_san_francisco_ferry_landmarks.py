#!/usr/bin/env python3
"""Photo-reviewed Ferry Building district landmark mesh generators.

The exact footprint, tier outlines and building-part addresses come from the
pinned BBBike OSM snapshot. TheWorld generates original geometric facades,
roofs and architectural lighting from documented heights and photographic facts.
"""
import argparse
import math
from pathlib import Path
import json
import zipfile

import numpy as np
import osmium
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU, RasterGrid
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

REGION=REPO_ROOT/'north-america/united-states/california/san-francisco/ferry-building'
RAW=REPO_ROOT/'raw-sources/san-francisco'
MODELS={
    'ferry-building':(558731934,74.676,2),
    'hyatt-regency':(28319370,83.,20),
    'two-embarcadero-center':(32612520,126.,31),
    'three-embarcadero-center':(32612538,126.,31),
    'four-embarcadero-center':(616812910,173.7,45),
    '101-california':(1279505488,183.,48),
    'southern-pacific-building':(132238425,60.05,12),
    'audiffred-building':(193054136,13.5,3),
}
PART_IDS={
  558731934:[24460886,404449724,*range(406710833,406710840)],
  28319370:list(range(944095688,944095708)),
  32612520:list(range(944870409,944870412)),
  32612538:[944870403,944870407,944870408],
  616812910:[616812906,616812907,616812908,616812909,616812911],
  1279505488:[436484073,436484078,1279505487],
}


def load_main(path):
    if path.suffix=='.zip':
        with zipfile.ZipFile(path) as z:
            doc=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))
    else:doc=json.loads(path.read_text())
    want={v[0] for v in MODELS.values()}; result={}
    for f in doc['features']:
        a=f['properties']; key=str(a.get('osm_id') or a.get('uid','')).split('/')[-1]
        if not key.isdigit() or int(key) not in want:continue
        g=sh.geometry.shape(f['geometry']);c=g.centroid
        lon=float(a.get('centroidLon',a.get('lon',c.x)));lat=float(a.get('centroidLat',a.get('lat',c.y)))
        result[int(key)]=(LocalENU(lon,lat),g,a)
    if set(result)!=want:raise ValueError(f'missing footprints: {want-set(result)}')
    return result


def load_parts(path):
    ids={x for values in PART_IDS.values() for x in values}; result={}
    factory=osmium.geom.WKBFactory()
    fp=osmium.FileProcessor(path).with_areas().with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(osmium.filter.KeyFilter('building:part'))
    for a in fp:
        if a.orig_id() not in ids:continue
        result[a.orig_id()]=(sh.from_wkb(factory.create_multipolygon(a)),{k:v for k,v in a.tags})
    if set(result)!=ids:raise ValueError(f'missing building parts: {ids-set(result)}')
    return result


def local_geom(g,enu,simplify=.13):
    def transform(xy):
        return np.column_stack(((xy[:,0]-enu.lon0)*enu.m_per_lon, -(xy[:,1]-enu.lat0)*enu.m_per_lat))
    return sh.orient_polygons(sh.transform(g,transform).simplify(simplify,preserve_topology=True), exterior_cw=True)


def polys(g):
    if g.is_empty:return []
    return [g] if g.geom_type=='Polygon' else [p for p in g.geoms if p.geom_type=='Polygon']


def edges(g):
    for p in polys(sh.orient_polygons(g,exterior_cw=True)):
        for r in (p.exterior,*p.interiors):
            a=np.asarray(r.coords)
            for u,v in zip(a[:-1],a[1:]):
                if np.linalg.norm(v-u)>.035:yield u,v


def xyz(p,y):return (float(p[0]),float(y),float(p[1]))


def wall(m,a,b,y0,y1,off=0.):
    d=b-a;length=np.linalg.norm(d)
    if length<.035 or y1-y0<.025:return
    n=np.array([-d[1],d[0]])/length;p=a+n*off;q=b+n*off
    m.add_quad(xyz(p,y0),xyz(q,y0),xyz(q,y1),xyz(p,y1),(0,0),(length/3,0),(length/3,(y1-y0)/3),(0,(y1-y0)/3))


def band(m,a,b,y,h,depth):
    v=b-a;length=np.linalg.norm(v)
    if length<.05:return
    p=(a+b)/2
    m.add_box(p[0],y,p[1],length,h,depth,yaw=math.atan2(v[1],v[0]),cap_bottom=True,uv_meter_tile=3.)


def roof(m,g,y):
    for p in polys(g):
        for t in sh.constrained_delaunay_triangles(p).geoms:
            a=np.asarray(t.exterior.coords)[:3]
            if len(a)!=3 or t.area<1e-6:continue
            cross=(a[1,0]-a[0,0])*(a[2,1]-a[0,1])-(a[1,1]-a[0,1])*(a[2,0]-a[0,0])
            if cross>0:a=a[::-1]
            pos=np.array([xyz(x,y) for x in a])
            m.add_mesh(pos,np.array([0,1,2]),nor=np.tile([0.,1.,0.],(3,1)),uv=a/4)


def solid(side,top,g,y0,y1):
    for a,b in edges(g):wall(side,a,b,y0,y1)
    roof(top,g,y1)


def materials(tint=(.92,.91,.86),glass=(.64,.77,.85)):
    return dict(
       stone=MeshBuilder('mat_stone_travertine_warm',base_color=(*tint,1)),
       concrete=MeshBuilder('mat_concrete_architectural',base_color=(*tint,1)),
       glass=MeshBuilder('mat_glass_clear_structural',base_color=(*glass,1),emissive=(.16,.20,.27)),
       steel=MeshBuilder('mat_metal_anodized_silver',base_color=(.44,.47,.48,1)),
       roof=MeshBuilder('mat_concrete_architectural',base_color=(.50,.52,.53,1)),
       led=MeshBuilder('mat_led_accent_secondary',base_color=(1.,.86,.59,1),emissive=(1.,.79,.44)),
       warm=MeshBuilder('architectural_luminaire',base_color=(1.,.89,.64,1),emissive=(1.,.78,.44)),
    )


def facade(m,g,y0,y1,bay_width=2.65,pier=.48,spandrel=.62,lobby=False,light=False):
    """One floor of true recessed panes with perimeter piers and reveals."""
    s=m['stone'];glass=m['glass'];metal=m['steel'];led=m['led'];h=y1-y0
    lower=y0+min(spandrel*.58,h*.18); upper=y1-min(spandrel*.42,h*.14)
    for a,b in edges(g):
        delta=b-a; length=np.linalg.norm(delta)
        if length<1.1:
            wall(s,a,b,y0,y1);continue
        tangent=delta/length;n=np.array([-tangent[1],tangent[0]])
        count=max(1,round(length/bay_width)); span=length/count
        pwidth=min(pier,span*.60); recess=.42 if not lobby else .57
        wall(s,a,b,y0,lower)
        wall(s,a,b,upper,y1)
        # Continuous masonry sill and soffit, with the full recess depth.
        s.add_quad(xyz(a,lower),xyz(b,lower),xyz(b-n*recess,lower),xyz(a-n*recess,lower))
        s.add_quad(xyz(a,upper),xyz(a-n*recess,upper),xyz(b-n*recess,upper),xyz(b,upper))
        wall(s,a,a+tangent*pwidth*.5,lower,upper)
        wall(s,b-tangent*pwidth*.5,b,lower,upper)
        for k in range(count):
            p=a+delta*k/count;q=a+delta*(k+1)/count
            c=p+tangent*pwidth*.5;d=q-tangent*pwidth*.5
            if k<count-1:wall(s,d,q+tangent*pwidth*.5,lower,upper)
            cp,dp=c-n*recess,d-n*recess
            wall(glass,c,d,lower,upper,-recess)
            wall(s,c,cp,lower,upper);wall(s,dp,d,lower,upper)
            mid=(c+d)/2-n*(recess-.035)
            if span>2.4 or lobby:
                wall(metal,mid-tangent*.04,mid+tangent*.04,lower,upper,.02)
                if lobby:wall(metal,cp,dp,lower+(upper-lower)*.66,lower+(upper-lower)*.66+.075,.018)
            if light and k%3==1:wall(led,c+delta/count*.12,d-delta/count*.12,lower+.09,lower+.17,-recess+.07)


def parapet(m,g,y,level=.55):
    for a,b in edges(g):band(m['concrete'],a,b,y+level*.5,level,.33)


def rooftop_units(m,g,y,h=1.7):
    # Small ancillary service blocks and vents occupy the actual roof envelope.
    best=max(polys(g),key=lambda p:p.area)
    c=np.array(best.representative_point().coords[0]);area=best.area
    size=min(8.,math.sqrt(area)*.21)
    if size<1.2:return
    m['concrete'].add_box(c[0],y+h*.45,c[1],size,h*.90,size*.62)
    for t in (-.25,.25):
        m['steel'].add_box(c[0]+t*size,y+h,c[1],size*.25,.30,size*.40)


def tiered(name,outline,part_shapes,top,floors,hyatt=False):
    m=materials((.82,.82,.78) if hyatt else (.93,.91,.86),(.60,.68,.72) if hyatt else (.34,.46,.52))
    # The floor-by-floor union precisely follows mapped building-part levels.
    # Each disjoint part retains its own height; no duplicate walls are emitted.
    levels=[]
    for f in range(1,floors+1):
        g=sh.union_all([p for p,n in part_shapes if n>=f])
        if g.is_empty:raise ValueError(f'{name}: missing floor {f}')
        levels.append(sh.orient_polygons(g,exterior_cw=True))
    solid(m['concrete'],m['roof'],outline,-2.8,0.)
    # Reserve a narrow parapet/cap below the verified architectural height.
    roof_height=top-.85;dy=roof_height/floors
    for k,g in enumerate(levels):
        b=k*dy;t=(k+1)*dy
        facade(m,g,b,t,bay_width=3.0 if hyatt else 2.62,pier=.87 if hyatt else .60,
               spandrel=.91 if hyatt else .76,lobby=k==0,light=k==0 or k%9==4)
        if k==len(levels)-1:
            roof(m['roof'],g,t);parapet(m,g,t,.70);rooftop_units(m,g,t,.66)
            continue
        terrace=sh.difference(g,levels[k+1]);
        if terrace.area>.25:
            roof(m['roof'],terrace,t)
            if hyatt:
                # Narrow exposed terrace slabs, as seen on the actual wedge.
                for a,c in edges(g):
                    if terrace.buffer(.1).covers(sh.Point((a+c)/2)):
                        band(m['concrete'],a,c,t-.12,.25,.60)
                        if np.linalg.norm(c-a)>2:
                            band(m['steel'],a,c,t+.78,.12,.09)
                            e=c-a;n=max(2,round(np.linalg.norm(e)/2.1))
                            for i in range(n+1):
                                p=a+e*i/n;m['steel'].add_box(p[0],t+.42,p[1],.09,.86,.09)
            else:
                for p in polys(terrace):rooftop_units(m,p,t,.60)
        if k==0:
            for a,c in edges(g):band(m['concrete'],a,c,t,.25,.65)
    if not hyatt:
        # The downtown partnership documents the annual four-tower holiday
        # outline illumination. Thin warm LED strings trace the real corners
        # and each mapped tier roof, without reproducing a control program.
        for a,b in edges(outline):
            corner=sh.Point(a)
            rows=[k for k,g in enumerate(levels) if g.boundary.distance(corner)<.28]
            if rows and np.linalg.norm(b-a)>1.1:
                e=b-a;n=np.array([-e[1],e[0]])/np.linalg.norm(e);q=a+n*.11
                m['led'].add_tube(xyz(q,dy),xyz(q,(max(rows)+1)*dy),.083,segments=5)
        for g,k in zip(levels,range(len(levels))):
            if k+1==len(levels) or sh.difference(g,levels[k+1]).area>.25:
                for a,b in edges(g):
                    m['led'].add_tube(xyz(a,(k+1)*dy+.11),xyz(b,(k+1)*dy+.11),.08,segments=5)
    print(name,write_glb(REGION/'landmarks'/f'{name}.glb',list(m.values()),name))


def arch_opening(m,a,b,y0,y1,arch,depth=.45):
    """Arched window or portal, with radial stone archivolt and recessed glass."""
    s=m['stone']; glass=m['glass']; steel=m['steel'];length=np.linalg.norm(b-a)
    if length<1.5:return
    tangent=(b-a)/length;n=np.array([-tangent[1],tangent[0]])
    c=(a+b)/2;r=min(length*.33,arch);spring=y1-r-.23
    if spring<=y0+.5:spring=y0+.5
    left=c-tangent*r;right=c+tangent*r
    wall(s,a,left,y0,spring);wall(s,right,b,y0,spring)
    wall(glass,left,right,y0,spring,-depth)
    center=xyz(c-n*depth,spring);verts=[center];inds=[]
    angles=np.linspace(0.,math.pi,13)
    points=[(c+tangent*r*math.cos(t),spring+r*math.sin(t)) for t in angles]
    for x,y in points:verts.append(xyz(x-n*depth,y))
    # Determine winding by analytical exterior normal.
    for i in range(12):inds.extend([0,i+1,i+2])
    glass.add_mesh(np.array(verts),np.array(inds),nor=np.tile([n[0],0,n[1]],(len(verts),1)))
    for i in range(12):
        p,py=points[i];q,qy=points[i+1]
        s.add_quad(xyz(q,qy),xyz(p,py),xyz(p,y1),xyz(q,y1))
        pp=c+tangent*(r+.21)*math.cos(angles[i]);qq=c+tangent*(r+.21)*math.cos(angles[i+1]);pyp=spring+(r+.21)*math.sin(angles[i]);qyq=spring+(r+.21)*math.sin(angles[i+1])
        s.add_quad(xyz(pp+n*.15,pyp),xyz(qq+n*.15,qyq),xyz(q+n*.15,qy),xyz(p+n*.15,py))
        s.add_quad(xyz(p,py),xyz(p-n*depth,py),xyz(q-n*depth,qy),xyz(q,qy))
    wall(s,a,left,spring,y1);wall(s,right,b,spring,y1)
    wall(s,left,left-n*depth,y0,spring);wall(s,right-n*depth,right,y0,spring)
    mid=c-n*(depth-.035)
    wall(steel,mid-tangent*.045,mid+tangent*.045,y0,spring+r-.15)
    wall(steel,left-n*(depth-.02),right-n*(depth-.02),spring-.04,spring+.04)
    for frac in (-.58,.58):
        h=spring+math.sqrt(max(0,r*r-(r*frac)**2)); p=c+tangent*r*frac-n*(depth-.025)
        wall(steel,p-tangent*.035,p+tangent*.035,y0,h)


def arcade(m,g,y0,y1,bay=6.,arch=3.0):
    for a,b in edges(g):
        length=np.linalg.norm(b-a)
        if length<2.8:wall(m['stone'],a,b,y0,y1);continue
        n=max(1,round(length/bay));v=(b-a)/n
        for k in range(n):arch_opening(m,a+v*k,a+v*(k+1),y0,y1,arch)


def rectangle(center,u,v,half_w,half_d):
    c=np.array(center);pts=[c-u*half_w-v*half_d,c-u*half_w+v*half_d,c+u*half_w+v*half_d,c+u*half_w-v*half_d]
    return sh.orient_polygons(Polygon(pts),exterior_cw=True)


def oriented_gable(m,g,center,u,v,w,d,y,rise):
    # Long roof surfaces with real ridge, standing seams and a solid gabled end.
    r=m['roof'];s=m['stone'];c=np.asarray(center)
    p0=c-u*w/2-v*d/2;p1=c+u*w/2-v*d/2;p2=c+u*w/2+v*d/2;p3=c-u*w/2+v*d/2
    a=c-u*w/2;b=c+u*w/2
    r.add_quad(xyz(p0,y),xyz(a,y+rise),xyz(b,y+rise),xyz(p1,y))
    r.add_quad(xyz(a,y+rise),xyz(p3,y),xyz(p2,y),xyz(b,y+rise))
    for p,q,t in [(p0,p3,a),(p2,p1,b)]:
        xyzs=np.array([xyz(p,y),xyz(q,y),xyz(t,y+rise)])
        s.add_mesh(xyzs,np.array([0,1,2]))
    # Approximate zinc/lead roof seams and ridge line.
    for i in range(max(2,round(w/2.8))+1):
        p=c-u*w/2+u*w*i/max(2,round(w/2.8))
        m['steel'].add_tube(xyz(p-v*d/2,y+.046),xyz(p,y+rise+.046),.045,segments=4)
        m['steel'].add_tube(xyz(p,y+rise+.046),xyz(p+v*d/2,y+.046),.045,segments=4)
    m['steel'].add_tube(xyz(a,y+rise+.065),xyz(b,y+rise+.065),.075,segments=5)


def ferry(outline,part_shapes):
    m=materials((.81,.80,.76),(.43,.55,.59));m['roof'].double_sided=True
    m['dial']=MeshBuilder('clock_face_ivory',base_color=(.88,.9,.83,1),metallic=0,roughness=.58,emissive=(.30,.31,.23))
    m['bronze']=MeshBuilder('mat_metal_champagne_bronze',base_color=(.30,.30,.26,1))
    # Original 659-ft-long steel-frame terminal, sandstone-grey arcade facade.
    solid(m['concrete'],m['roof'],outline,-2.8,0)
    arcade(m,outline,0.4,6.45,5.8,2.2)
    arcade(m,outline,7.15,12.95,5.8,2.4)
    for a,b in edges(outline):
        for y,h in [(.3,.55),(6.8,.65),(13.15,.72)]:band(m['stone'],a,b,y,h,.64)
        if np.linalg.norm(b-a)>4:band(m['warm'],a,b,13.48,.10,.14)
    roof(m['roof'],outline,13.35)
    # The longitudinal skylit nave, wings and bay-facing triple gables follow
    # the building's surveyed diagonal axis. Main roof remains within outline.
    u=np.array([.594,.804]);v=np.array([-u[1],u[0]])
    allpts=np.concatenate([np.asarray(p.exterior.coords)[:-1] for p in polys(outline)])
    uu=allpts@u;vv=allpts@v
    length=uu.max()-uu.min();center=u*(uu.max()+uu.min())/2+v*(-1.2)
    # Three parallel nave gables read distinctly at either longitudinal end
    # (the actual elevated waterfront photo shows all three end gables).
    for shift,width,rise in [(-16.,14.2,3.5),(0.,17.5,4.8),(16.,14.2,3.5)]:
        oriented_gable(m,outline,center+v*shift,u,v,length-4.,width,13.47,rise)
    # Street-side projecting central pavilion occupies its surveyed footprint.
    oriented_gable(m,outline,center+v*27.4,u,v,41.,8.8,13.47,2.8)
    # Real narrow central skylit nave: transparent-looking structural glass;
    # exposed thin steel beams follow the length and the pitched roof profile.
    skylight=center
    for side in (-1,1):
        a=skylight-u*(length-16)/2;b=skylight+u*(length-16)/2
        c=a+v*side*3.7;d=b+v*side*3.7
        m['glass'].add_quad(xyz(a,18.44),xyz(b,18.44),xyz(d,16.65),xyz(c,16.65))
        for q in np.linspace(0,1,34):
            p=a+(b-a)*q;m['steel'].add_tube(xyz(p,18.49),xyz(p+v*side*3.7,16.71),.095,segments=5)
    # Clock tower follows its actual OSM building-part contours (exact base
    # position and upper tier footprints). Owner's 245ft tower-top height is
    # used; OSM 83.1m flagpole point is intentionally not counted as architecture.
    order=[404449724,406710833,406710834,406710835,406710836,406710837,406710838]
    heights=[43.5,50.5,54.2,60.5,64.5,68.2,70.]
    base=13.2
    for oid,yt in zip(order,heights):
        shape=part_shapes[oid][0]
        if oid==404449724:
            # Long sandstone shaft is mostly blank, with vertically recessed
            # slender slit windows and corner pilasters seen in LOC photograph.
            solid(m['stone'],m['roof'],shape,base,yt)
            for a,b in edges(shape):
                v=b-a; l=np.linalg.norm(v);t=v/l;n=np.array([-t[1],t[0]]);c=(a+b)/2
                for yy in (18.7,25.3,29.8):
                    panel_a=c-t*.18+n*.021;panel_b=c+t*.18+n*.021
                    wall(m['glass'],panel_a,panel_b,yy,yy+1.7,.026)
                    band(m['stone'],panel_a-t*.14,panel_b+t*.14,yy,.12,.20)
                for p in (a+t*.48,b-t*.48):
                    band(m['stone'],p-t*.23+n*.20,p+t*.23+n*.20,(base+yt)/2,yt-base,.34)
                for y in (base+.6,yt-.8):band(m['stone'],a,b,y,.4,.66)
        elif oid in (406710833,406710835):
            facade(m,shape,base+.15,yt-.15,2.0,.68,.89,lobby=False)
        elif oid==406710837:
            facade(m,shape,base,yt,1.45,.33,.5,lobby=False)
        elif oid==406710838:
            c=np.array(shape.centroid.coords[0]);m['bronze'].add_lathe(c[0],c[1],[(1.20,base),(1.16,base+.55),(.8,yt-.22),(.13,yt)],segments=20)
        else:solid(m['stone'],m['roof'],shape,base,yt)
        roof(m['stone'],shape,yt)
        if oid not in (406710837,406710838):
            for a,b in edges(shape):band(m['stone'],a,b,yt-.12,.39,.50)
        base=yt
    # Four 22-ft clock faces mounted immediately above the slender shaft.
    clock=part_shapes[404449724][0]; aseq=list(edges(clock));dial_y=35.7
    for a,b in aseq:
        vector=b-a;L=np.linalg.norm(vector)
        if L<8:continue
        t=vector/L;n=np.array([-t[1],t[0]]);p=(a+b)/2+n*.28
        radius=3.3528;ang=np.linspace(0,math.tau,49)
        verts=[xyz(p,dial_y)]+[xyz(p+t*radius*math.cos(k),dial_y+radius*math.sin(k)) for k in ang]
        inds=[v for i in range(48) for v in (0,i+2,i+1)]
        m['dial'].add_mesh(np.array(verts),np.array(inds),nor=np.tile([n[0],0,n[1]],(len(verts),1)))
        p0=p+n*.11
        rim=[xyz(p0+t*radius*math.cos(k),dial_y+radius*math.sin(k)) for k in ang]
        m['bronze'].add_polyline_tube(rim,.14,segments=6)
        for i in range(12):
            k=math.tau*i/12; q=p0+t*radius*.82*math.cos(k); y=dial_y+radius*.82*math.sin(k)
            q2=p0+t*radius*.91*math.cos(k); y2=dial_y+radius*.91*math.sin(k)
            m['bronze'].add_tube(xyz(q,y),xyz(q2,y2),.075,segments=5)
        # Static illustrative hands, independent from the historical clock mechanism.
        for k,len_m in [(math.radians(51),1.85),(math.radians(138),2.5)]:
            m['bronze'].add_tube(xyz(p0,dial_y),xyz(p0+t*len_m*math.cos(k),dial_y+len_m*math.sin(k)),.092,segments=6)
        m['warm'].add_tube(xyz(p0-t*radius*.55,dial_y-radius-.26),xyz(p0+t*radius*.55,dial_y-radius-.26),.055,segments=4)
    topc=np.array(part_shapes[406710838][0].centroid.coords[0]);
    m['bronze'].add_lathe(topc[0],topc[1],[(.15,70.),(.23,70.35),(.16,71.1),(.05,72.1),(.035,74.676)],segments=16)
    print('ferry-building',write_glb(REGION/'landmarks/ferry-building.glb',list(m.values()),'Ferry Building'))


def california(outline,parts):
    m=materials((.89,.83,.79),(.67,.78,.85))
    # The cylinder's serrated pilaster footprint is mapped down to small bays.
    # Simplification below 1m retains the major circular facets and flat faces.
    tall=sh.orient_polygons(parts[436484078][0].simplify(.95,preserve_topology=True),exterior_cw=True)
    solid(m['stone'],m['roof'],outline,-2.8,0)
    low=sh.union_all([parts[436484073][0],parts[1279505487][0]])
    for k in range(4):facade(m,low,k*4.2,(k+1)*4.2,3.7,.63,.85,lobby=k==0,light=k==0)
    roof(m['roof'],low,16.8);parapet(m,low,16.8,.55)
    for k in range(48):
        b=k*182.3/48;t=(k+1)*182.3/48
        facade(m,tall,b,t,2.65,.45,.61,lobby=k==0,light=k%13==5)
    roof(m['roof'],tall,182.3);parapet(m,tall,182.3,.70)
    # Photo-visible glass plaza atrium attached to the base of the tower.
    # A sloping glazed roof is fitted to the west low-rise envelope.
    l=max(polys(parts[436484073][0]),key=lambda p:p.area);center=np.array(l.centroid.coords[0]);
    g=rectangle(center,np.array([.986,-.167]),np.array([.167,.986]),8.0,10.5)
    if l.covers(g):
        # Triangular greenhouse extrusion and real mullion ribs.
        u=np.array([.986,-.167]);v=np.array([.167,.986]);a=center-u*8;b=center+u*8
        for side in (-1,1):
            p=a+v*side*10.5;q=b+v*side*10.5
            m['glass'].add_quad(xyz(p,16.8),xyz(q,16.8),xyz(b,24.5),xyz(a,24.5))
            for t in np.linspace(0,1,10):
                r=a+(b-a)*t;m['steel'].add_tube(xyz(r+v*side*10.5,16.85),xyz(r,24.55),.12,segments=5)
    print('101-california',write_glb(REGION/'landmarks/101-california.glb',list(m.values()),'101 California Street'))


def heritage(name,outline,height,floors,small=False):
    m=materials((.88,.82,.73) if not small else (.85,.82,.74),(.48,.61,.67))
    brick=MeshBuilder('mat_concrete_architectural',base_color=(.55,.29,.21,1));m['brick']=brick
    solid(m['stone'],m['roof'],outline,-2.8,0)
    if small:
        # Two-storey red brick structure with slate mansard third story,
        # divided storefronts, ivory cornices and paired curved-headed windows.
        facade(m,outline,0,4.45,2.0,.32,.55,lobby=True,light=True)
        saved=m['stone'];m['stone']=brick;arcade(m,outline,4.60,8.4,3.25,1.1);m['stone']=saved
        roof(m['roof'],outline,8.6)
        g2=outline.buffer(-2.15,join_style='mitre');g3=outline.buffer(-2.60,join_style='mitre');c0=np.array(max(polys(outline),key=lambda q:q.area).centroid.coords[0])
        m['roof'].double_sided=True
        for a,b in edges(outline):
            band(m['stone'],a,b,4.56,.28,.44);band(m['stone'],a,b,8.54,.42,.65)
            da=a-c0;db=b-c0;pa=a-da*.15;pb=b-db*.15
            m['roof'].add_quad(xyz(a,8.65),xyz(b,8.65),xyz(pb,12.8),xyz(pa,12.8))
            length=np.linalg.norm(b-a);v=(b-a)/length;n=np.array([-v[1],v[0]])
            for q in np.linspace(.12,.88,max(2,round(length/3.7))):
                p=a+(b-a)*q-n*.62
                u1=p-v*.68;u2=p+v*.68
                wall(m['stone'],u1-v*.10,u2+v*.10,9.38,11.94)
                wall(m['glass'],u1,u2,9.61,11.55,.13)
                wall(m['steel'],p-v*.038,p+v*.038,9.61,11.55,.18)
                band(m['stone'],u1-v*.14,u2+v*.14,11.98,.20,.45)
            # Stone corner quoins and a finely layered cornice profile.
            for frac in (0.,1.):
                p=a+(b-a)*frac
                for k in range(12):m['stone'].add_box(p[0],4.68+k*.32,p[1],.46,.24,.46,cap_bottom=True)
        roof(m['roof'],g2,12.8);parapet(m,g3,12.8,.70)
    else:
        # 1916 Southern Pacific railroad headquarters: stone arcaded base,
        # tall brown masonry shaft, repetitive tripartite windows and cornice.
        arcade(m,outline,.3,7.2,7.2,2.75)
        for a,b in edges(outline):
            for y,th in [(7.45,.45),(12.9,.4),(height-7.1,.50),(height-.5,.85)]:band(m['stone'],a,b,y,th,1.12)
        facade(m,outline,7.4,12.7,3.5,.8,.95,lobby=True,light=True)
        old=m['stone'];m['stone']=brick
        for y0,y1 in zip(np.linspace(12.7,height-7.2,9)[:-1],np.linspace(12.7,height-7.2,9)[1:]):facade(m,outline,y0,y1,3.2,1.48,1.55,light=False)
        m['stone']=old
        facade(m,outline,height-7.1,height-1.0,3.24,1.10,1.5,light=False)
        roof(m['roof'],outline,height-.95);parapet(m,outline,height-.95,.9);rooftop_units(m,outline,height-.95,.85)
        # Real projecting cornice brackets beneath the roofline.
        for a,b in edges(outline):
            v=b-a;n=max(1,round(np.linalg.norm(v)/1.35))
            for k in range(n):
                p=a+v*(k+.5)/n;m['stone'].add_box(p[0],height-1.0,p[1],.35,.62,.8,yaw=math.atan2(v[1],v[0]),cap_bottom=True)
    print(name,write_glb(REGION/'landmarks'/f'{name}.glb',list(m.values()),name))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--osm-pbf',type=Path,default=RAW/'planning/SanFrancisco.osm.pbf')
    parser.add_argument('--footprints',type=Path,default=RAW/'ferry-building/osm/ferry-building.zip')
    parser.add_argument('--only',choices=MODELS)
    args=parser.parse_args();main=load_main(args.footprints);parts=load_parts(args.osm_pbf)
    for name,(oid,top,nfloors) in MODELS.items():
        if args.only and name!=args.only:continue
        enu,g,props=main[oid];outline=local_geom(g,enu,.13)
        ps={i:(local_geom(parts[i][0],enu,.13),parts[i][1]) for i in PART_IDS.get(oid,[])}
        if oid==558731934:ferry(outline,ps)
        elif oid==1279505488:california(outline,ps)
        elif oid in (28319370,32612520,32612538,616812910):
            tiered(name,outline,[(g,int(t['building:levels'])) for g,t in ps.values()],top,nfloors,oid==28319370)
        else:heritage(name,outline,top,nfloors,oid==193054136)


if __name__=='__main__':main()
