"""Airside geometry for TheWorld. OSM geometries and factual dimensions only.

Polygon operations are in the parent region's ENU metres. Distances between
runway ends are checked against the declared pavement length. This visual
model has no navigation or operational use.
"""
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np
import shapely as sh
from shapely.geometry import shape, mapping

from gltf_util import MeshBuilder, write_glb, encode_png_rgba
from vector_shoreline import _mesh

SCHEMA = 'theworld.airfield-network/v1'
STANDARD = 'https://www.caac.gov.cn/PHONE/XXGK_17/XXGK/BZGF/HYBZ/202112/P020240124587371852795.pdf#page=69'


def extract_airfield(pbf_path, bounds):
    """Read OSM ways and nodes in the supplied lon-lat box, preserving references."""
    import osmium
    box = sh.box(*bounds)
    factory=osmium.geom.WKBFactory()
    output=[]
    keys=('aeroway','area:aeroway','proposed:aeroway','construction:aeroway','disused:aeroway')
    proc=(osmium.FileProcessor(Path(pbf_path)).with_areas()
          .with_filter(osmium.filter.KeyFilter(*keys)))
    for o in proc:
        t=o.tags
        kind=t.get('aeroway') or t.get('area:aeroway')
        is_area=(t.get('area')=='yes' or 'area:aeroway' in t or
                 kind in ('aerodrome','apron','taxiway_area','terminal','helipad','hangar','stopway'))
        try:
            if o.is_node():
                obj=sh.Point(o.location.lon,o.location.lat)
                uid=f'node/{o.id}'
            elif o.is_way():
                if is_area and o.is_closed():
                    continue
                obj=sh.from_wkb(factory.create_linestring(o))
                uid=f'way/{o.id}'
            elif o.is_area():
                if o.from_way() and not is_area:
                    continue
                obj=sh.from_wkb(factory.create_multipolygon(o))
                uid=('way/' if o.from_way() else 'relation/')+str(o.orig_id())
                if not obj.is_valid:
                    obj=sh.make_valid(obj)
            else:
                continue
        except (ValueError, RuntimeError):
            continue
        if not obj.is_empty and box.intersects(obj):
            output.append(dict(type='Feature',id=uid,properties=dict(t),geometry=mapping(obj)))
    return sorted(output,key=lambda f:f['id'])


def project(enu, xy):
    return (np.asarray(xy)-[enu.lon0,enu.lat0])*[enu.m_per_lon,-enu.m_per_lat]


def _width(t, default):
    match=re.fullmatch(r'\s*(\d+\.?\d*)\s*m?\s*',str(t.get('width','')))
    v=float(match[1]) if match else default
    return v if .1<=v<=90 else default


def _polygonal(g):
    return sh.union_all([p for p in sh.get_parts(sh.make_valid(g)) if p.geom_type in ('Polygon','MultiPolygon')])


def _run(r, enu):
    p0,p1=project(enu,r['endpoints'])
    axis=p1-p0
    length=float(np.linalg.norm(axis))
    if abs(length-r['lengthM'])>max(30,.015*r['lengthM']):
        raise ValueError(f"{r['ref']} OSM axis and published length disagree: {length:.1f} m")
    axis/=length
    return .5*(p0+p1)-.5*r['lengthM']*axis, axis, np.array([-axis[1],axis[0]])


def runway_box(enu, r, extra=0., extension=0.):
    base,u,v=_run(r,enu)
    w=.5*r['widthM']+extra
    return sh.Polygon([base+u*x+v*z for x,z in [(-extension,-w),(-extension,w),
                       (r['lengthM']+extension,w),(r['lengthM']+extension,-w)]])


def airfield_plan(features, enu, runways, taxiway_width=23., exclude=None):
    """Create exclusive pavement masks and a separate WGS84 source network."""
    rows={'taxiways':[], 'parkingPositions':[], 'aprons':[], 'inProgress':[], 'disused':[]}
    items={k:[] for k in ('apron','taxiway','yellow','runway','shoulder','grass')}
    for f in features:
        t=f['properties']
        tag=t.get('aeroway') or t.get('area:aeroway')
        if tag in ('construction','proposed','disused','abandoned') or any(
                k in t for k in ('construction:aeroway','proposed:aeroway','disused:aeroway')):
            rows['disused' if tag in ('disused','abandoned') or 'disused:aeroway' in t else 'inProgress'].append(f)
            continue
        if tag not in ('apron','taxiway','taxilane','parking_position'):
            continue
        obj=sh.transform(shape(f['geometry']),lambda xy:project(enu,xy))
        if obj.geom_type in ('Polygon','MultiPolygon') and tag!='parking_position':
            if tag=='apron':
                items['apron'].append(obj)
                rows['aprons'].append(f)
            else:
                items['taxiway'].append(obj)
                rows['taxiways'].append(f)
        elif tag=='parking_position':
            rows['parkingPositions'].append(f)
            if obj.geom_type=='LineString':
                items['yellow'].append(obj.buffer(.15,cap_style='flat',join_style='round'))
        elif tag in ('taxiway','taxilane') and obj.geom_type=='LineString':
            width=(taxiway_width(t) if callable(taxiway_width) else taxiway_width)
            width=_width(t,width)
            rows['taxiways'].append({**f,'renderedWidthM':width,'widthSource':'OSM' if 'width' in t else 'estimated'})
            items['taxiway'].append(obj.buffer(.5*width,quad_segs=4))
            items['yellow'].append(obj.buffer(.17,quad_segs=3))
    for runway in runways:
        if runway.get('status','active') not in ('active','operational'):
            continue
        items['runway'].append(runway_box(enu,runway))
        if runway.get('shoulderM'):
            items['shoulder'].append(runway_box(enu,runway,runway['shoulderM']))
        if runway.get('stripWidthM'):
            items['grass'].append(runway_box(enu,runway,.5*(runway['stripWidthM']-runway['widthM']),
                                             .5*(runway['stripLengthM']-runway['lengthM'])))
    masks={k:sh.union_all(v,grid_size=.01) for k,v in items.items()}
    if exclude is not None:
        for k in ('grass','taxiway','apron','yellow'):
            masks[k]=sh.difference(masks[k],exclude,grid_size=.01)
    occupied=sh.Polygon()
    for key in ('runway','taxiway','shoulder','apron','grass'):
        masks[key]=_polygonal(sh.difference(masks[key],occupied,grid_size=.01))
        occupied=sh.union(occupied,masks[key],grid_size=.01)
    masks['yellow']=_polygonal(sh.intersection(masks['yellow'],
                          sh.union(masks['taxiway'],masks['apron']),grid_size=.01))
    return masks, rows


def runway_paint(enu, runway):
    """Parametric white markings based on MH 5001. Symbols are original geometry."""
    start,u,v=_run(runway,enu)
    length,width=runway['lengthM'],runway['widthM']
    offsets=runway.get('thresholdOffsetM',0.)
    offsets=np.broadcast_to(np.atleast_1d(offsets),(2,))
    marks=[]
    def rect(x0,z0,x1,z1):
        return sh.Polygon([base+axis*z+lateral*x for x,z in ((x0,z0),(x1,z0),(x1,z1),(x0,z1))])
    base,axis,lateral=start,u,v
    edge=width*.5
    for sign in (-1,1):
        marks.append(rect(sign*edge,0,sign*(edge-.9),length))
    for t in np.arange(offsets[0]+110,length-offsets[1]-120,60):
        marks.append(rect(-.45,t,.45,t+30))
    # Coordinates in character space, positive y is away from an approaching viewer.
    glyph={
        '0':[[(0,1),(0,8),(1,9),(3,9),(4,8),(4,1),(3,0),(1,0),(0,1)]],
        '1':[[(.5,7),(2.5,9),(2.5,0)]],
        '2':[[(0,7),(0,8),(1,9),(3,9),(4,8),(4,6),(0,2),(0,0),(4,0)]],
        '3':[[(0,9),(4,9),(4,5),(2,4.5),(4,4),(4,0),(0,0)]],
        '4':[[(3,0),(3,9),(0,3),(4,3)]],
        '5':[[(4,9),(0,9),(0,5),(3,5),(4,4),(4,1),(3,0),(0,0)]],
        '6':[[(4,9),(1,9),(0,8),(0,1),(1,0),(3,0),(4,1),(4,4),(3,5),(0,5)]],
        '7':[[(0,9),(4,9),(1,0)]],
        '8':[[(0,1),(0,8),(1,9),(3,9),(4,8),(4,1),(3,0),(1,0),(0,1)],[(0,4.5),(4,4.5)]],
        '9':[[(0,0),(3,0),(4,1),(4,8),(3,9),(1,9),(0,8),(0,5),(1,4),(4,4)]],
        'L':[[(0,9),(0,0),(4,0)]], 'R':[[(0,0),(0,9),(3,9),(4,8),(4,6),(3,5),(0,5),(4,0)]],
        'C':[[(4,9),(0,9),(0,0),(4,0)]]}
    for end,code in enumerate(runway['ref'].split('/')):
        axis=u*(1-2*end)
        lateral=v*(1-2*end)
        base=start+end*length*u+axis*offsets[end]
        count=8 if width>=57 else 6 if width>=42 else 4
        span=min(width/2-3,27)
        for sign in (-1,1):
            for k in range(count):
                x=(k+1)*span/count
                marks.append(rect(sign*(x-.5*span/count),6,sign*x,36))
            for d in range(1,7):
                if d==3 or d*150>=length*.45:
                    continue
                for b in range(3 if d<3 else 2 if d<5 else 1):
                    marks.append(rect(sign*(9+b*2.5),d*150,sign*(10.8+b*2.5),d*150+22.5))
            marks.append(rect(sign*9,400,sign*15,450))
        for idx,ch in enumerate(code):
            for line in glyph[ch]:
                origin=(idx-.5)*10 if idx<2 else 0
                pts=[base+axis*((53 if idx<2 else 82)+y*2)+lateral*(origin+(x-2)*1.5) for x,y in line]
                marks.append(sh.LineString(pts).buffer(.82,join_style='mitre',cap_style='square',mitre_limit=1.8))
        if offsets[end]:
            marks.append(rect(-edge,0,edge,1.8))
    return sh.union_all(marks,grid_size=.01)


def pavement_texture(kind):
    """Original tileable concrete joints and mowing variation, decorative only."""
    n=128
    yy,xx=np.mgrid[:n,:n]
    rng=np.random.default_rng(890)
    if kind=='grass':
        v=223+13*np.sin(np.pi*yy/32)+8*np.sin(np.pi*(xx+yy)/64)
        v=v+rng.normal(0,9,(n,n))
        c=np.stack([v*.94,v,v*.88],axis=-1)
    else:
        slab=rng.normal(0,6,(4,4))
        v=239+slab[yy//32,xx//32]+rng.normal(0,4,(n,n))
        v[(yy%32==0)|(xx%32==0)]*=.78
        c=np.stack([v,v,v*.99],axis=-1)
    return encode_png_rgba(np.dstack([c.clip(0,255),np.full((n,n),255)]).astype(np.uint8))


def compile_surfaces(features,enu,runways,grade,output,taxiway_width=23.,exclude=None,
                     provenance=None,future=(),lighting=False,plan=None,metadata=None,
                     textured=False):
    """Write local ENU physical surfaces and a separate GeoJSON-derived network."""
    if plan is None:
        plan=airfield_plan(features,enu,runways,taxiway_width,exclude)
    masks,rows=plan
    masks=dict(masks)
    active=[{**r,'status':'operational','designators':r['ref'].split('/')}
            for r in runways if r.get('status','active') in ('active','operational')]
    masks['white']=sh.union_all([runway_paint(enu,r) for r in active],grid_size=.01)
    # Light fixtures indicate general location and colour only. There is no
    # timing, approach path, or reproduction of an operational signal system.
    if lighting:
        lamps=[]
        for r in active:
            start,axis,lateral=_run(r,enu)
            n=math.ceil(r['lengthM']/60)
            for sign in (-1,1):
                for along in np.linspace(0,r['lengthM'],n+1):
                    lamps.append(sh.Point(start+axis*along+lateral*sign*(r['widthM']*.5+.5)))
        masks['lightsWhite']=sh.union_all(sh.buffer(lamps,.55,quad_segs=2))
    palette={
        'grass':((.154,.218,.104),-.035),
        'shoulder':((.18,.19,.187),-.01),
        'apron':((.393,.4,.38),0.),
        'taxiway':((.285,.304,.293),.005),
        'runway':((.235,.248,.242),.01),
        'yellow':((1.,.606,.02),.062),
        'white':((.935,.947,.905),.07),
        'lightsWhite':((.9,.91,.82),.14),
    }
    builders=[]
    areas={}
    for k,(color,lift) in palette.items():
        geom=masks.get(k)
        if geom is None or geom.is_empty:
            continue
        # Break long spans into pieces to follow the actual grade profile.
        x,z,X,Z=geom.bounds
        xx,zz=np.arange(x-1,X+151,150),np.arange(z-1,Z+151,150)
        cells=sh.box(xx[:-1],zz[:-1,None],xx[1:],zz[1:,None]).ravel()
        polys=sh.intersection(cells,geom)
        xy,idx=_mesh(polys[sh.area(polys)>0])
        if not len(idx): continue
        y=np.broadcast_to(np.asarray(grade(xy.astype(float))), (len(xy),))+lift
        if not np.isfinite(y).all():
            raise ValueError(f'Invalid airfield surface grade for {k}')
        texture=None
        uv=xy/8.
        if textured and k in ('apron','runway','taxiway','shoulder','grass'):
            texture=pavement_texture(k)
            base,u,v=_run(active[0],enu)
            uv=(xy-base)@np.stack([u,v],axis=1)/(54. if k=='grass' else 22.)
        builder=MeshBuilder('airfield.'+k,base_color=(*color,1.),metallic=.005,roughness=.88,base_color_png=texture,
                            emissive=(1.,.95,.80) if k.startswith('lights') else (0.,0.,0.))
        builder.add_mesh(np.insert(xy,1,y,axis=1),idx.ravel(),uv=uv,
                         nor=np.broadcast_to([0.,1.,0.],(len(xy),3)))
        builders.append(builder)
        areas[k]=round(geom.area,2)
    output=Path(output)
    output.mkdir(exist_ok=True,parents=True)
    path=output/'airfield.glb'
    stats=write_glb(path,builders,scene_name='Airfield')
    doc=dict(schema=SCHEMA,schemaVersion=1,crs='EPSG:4326',usage='visualization-only',
             runways=active,**rows,future=list(future),
             provenance=dict(attribution='© OpenStreetMap contributors',license='ODbL-1.0',
                             markingReference=STANDARD,**(provenance or {})),
             limitations='Paint and optional lights are approximate visual cues. Neither surveyed fixture positions nor live operating instructions. Untagged widths are estimates.',
             surfaceAreaM2=areas,
             asset=dict(path=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        bytes=stats['bytes'],triangles=stats['triangles'],primitives=len(builders)))
    doc.update(metadata or {})
    (output/'network.json').write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
    return doc
