#!/usr/bin/env python3
"""Golden Gate south: deterministic original architectural meshes in ENU metres.

The local reference file stores surveyed OSM plan rings, local bare-ground
samples, the USGS classified deck observations, and the OSM roadway alignment.
The source photographs are external visual reference only.
"""
from pathlib import Path
import argparse
import json
import math
import struct
import numpy as np
from shapely.geometry import Polygon
from shapely import constrained_delaunay_triangles
from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb

ROOT = Path(__file__).resolve().parents[1]
REGION = ROOT / 'north-america/united-states/california/san-francisco/golden-gate-south'
RAW = ROOT / 'raw-sources/san-francisco'
REF = REGION / 'building/references/model-geometry.json'
BOUNDS = [-122.481, 37.805, -122.4704, 37.812]
ORIGIN = ((BOUNDS[0] + BOUNDS[2]) / 2, (BOUNDS[1] + BOUNDS[3]) / 2)
M = LocalENU(*ORIGIN)
WATER = 0.969
KEYS = {
    'fort-point': 'relation/5504536',
    'round-house-cafe': 'way/112072207',
    'golden-gate-welcome-center': 'way/164569681',
    'bridge-cafe': 'way/112072220',
    'golden-gate-administration': 'way/112072211',
    'warming-hut': 'way/32777524',
}


def load(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def prepare_geometry():
    """Distil the public data into small, versioned numerical modelling inputs."""
    import osmium

    grid = RasterGrid(load(RAW / 'golden-gate-south/raster/ground.json'))
    inventory = load(RAW / 'planning/golden-gate-warming-hut-candidates.geojson')
    by_id = {f['id']: f for f in inventory['features']}
    records = {}
    for key, uid in KEYS.items():
        feature = by_id[uid]
        props = feature['properties']
        lon, lat = props['lon'], props['lat']
        ax, az = M.to_xz(lon, lat)
        rings = feature['geometry']['coordinates']
        assert feature['geometry']['type'] == 'Polygon'
        samples = [grid.sample(x, y) for x, y in rings[0][:-1]]
        base = round(float(np.median(samples)), 3)
        # Fort Point's floor is near the waterfront; the adjacent cliff is
        # distinct from its interior floor. Sample the open courtyard centre.
        if key == 'fort-point':
            base = round(float(grid.sample(lon, lat)), 3)
        local = []
        for ring in rings:
            rr = []
            for x, y in ring[:-1]:
                xx, zz = M.to_xz(x, y)
                rr.append([round(xx-ax, 4), round(zz-az, 4), round(grid.sample(x,y)-base, 3)])
            local.append(rr)
        records[key] = dict(uid=uid, lon=lon, lat=lat, baseAltM=base,
                            rings=local, groundSamplesM=samples, source='OpenStreetMap/Candidates')
    admin=records['golden-gate-administration']
    ax,az=M.to_xz(admin['lon'],admin['lat'])
    toll_ids=['way/25814380',*[f'way/{i}' for i in range(1387335714,1387335722)]]
    admin['tollPlaza']=[]
    for uid in toll_ids:
        f=by_id[uid];p=f['properties']
        rr=[]
        for ring in f['geometry']['coordinates']:
            rr.append([[round(M.to_xz(x,y)[0]-ax,4),round(M.to_xz(x,y)[1]-az,4),
                        round(grid.sample(x,y)-admin['baseAltM'],3)] for x,y in ring[:-1]])
        admin['tollPlaza'].append(dict(uid=uid,rings=rr))
    cross = load(RAW / 'planning/golden-gate-crossing-candidates.geojson')
    bridge_parts = {}
    for feature in cross['features']:
        name = feature['properties'].get('name', '')
        if name in ('San Francisco Tower', 'Marin Tower', 'South Anchorage',
                    'North Anchor', 'Pylon S1','Pylon S2','Pylon N1','Pylon N2'):
            props = feature['properties']
            bridge_parts[feature['id']] = dict(name=name, lon=props['lon'],lat=props['lat'],
                                                coordinates=feature['geometry']['coordinates'])
    roadway = {}
    class Roads(osmium.SimpleHandler):
        def way(self, w):
            if w.tags.get('name') == 'Golden Gate Bridge' and w.tags.get('highway') == 'motorway':
                roadway[str(w.id)] = dict(toll=w.tags.get('toll'), bridge=w.tags.get('bridge'),
                                         points=[[n.lon,n.lat] for n in w.nodes if n.location.valid()])
    Roads().apply_file(str(RAW/'planning/SanFrancisco.osm.pbf'),locations=True,idx='flex_mem')
    anchor = bridge_parts['way/1560010167']
    bridge = dict(lon=anchor['lon'],lat=anchor['lat'],baseAltM=WATER,parts=bridge_parts,
                  roadWays=roadway, profile=load(RAW/'planning/golden-gate-road-profile.json'))
    write(REF, dict(sourceLicense='ODbL-1.0, USGS public domain terrain/deck observations',
                    coordinateSystem='ENU Y-up meters; NAVD88 elevations',bounds=BOUNDS,
                    buildings=records,bridge=bridge))


def pt(x,y,z):
    return np.asarray((x,y,z),dtype=float)


def material(mid, rgb, **kwargs):
    return MeshBuilder(mid, material_id=mid, base_color=(*rgb,1), **kwargs)


def plain(name, rgb, emissive=None, **kwargs):
    return MeshBuilder(name,base_color=(*rgb,1),emissive=emissive or (0,0,0),**kwargs)


def quad(m, a,b,c,d, scale=2.0):
    p=list(map(np.asarray,(a,b,c,d)))
    u=max(np.linalg.norm(p[1]-p[0])/scale,.001)
    v=max(np.linalg.norm(p[3]-p[0])/scale,.001)
    m.add_quad(*p,(0,0),(u,0),(u,v),(0,v))


def polygon_rings(part):
    out=[]
    for i, ring in enumerate(part['rings']):
        r=np.array(ring,dtype=float)
        x,z=r[:,0],r[:,1]
        area=np.sum(x*np.roll(z,-1)-z*np.roll(x,-1))
        if (area>0)==(i==0):
            r=r[::-1]
        out.append(r.copy())
    return out


def roof_cap(m, rings, y, bottom=False):
    polygon=Polygon(rings[0][:,:2], [r[:,:2] for r in rings[1:]])
    for t in constrained_delaunay_triangles(polygon).geoms:
        p=np.array(t.exterior.coords[:3])
        heights=np.array([y(x,z) if callable(y) else y for x,z in p])
        v=np.column_stack((p[:,0],heights,p[:,1]))
        if (np.cross(v[1]-v[0],v[2]-v[0])[1]>0)==bottom:
            v=v[::-1]
        m.add_mesh(v,np.array([0,1,2]),uv=v[:,[0,2]]/3.)


def skirt(m, rings, floor):
    # Ground samples are attached to every surveyed exterior/interior vertex.
    for r in rings:
        for a,b in zip(r,np.roll(r,-1,axis=0)):
            ya=min(floor-.05,a[2]-2.6); yb=min(floor-.05,b[2]-2.6)
            quad(m,pt(a[0],ya,a[1]),pt(b[0],yb,b[1]),pt(b[0],floor,b[1]),pt(a[0],floor,a[1]))
    roof_cap(m,rings,floor)


def ring_band(m,rings,y0,y1):
    for r in rings:
        for a,b in zip(r,np.roll(r,-1,axis=0)):
            quad(m,pt(a[0],y0,a[1]),pt(b[0],y0,b[1]),pt(b[0],y1,b[1]),pt(a[0],y1,a[1]))


def edge(a,b):
    a=np.asarray(a[:2]);b=np.asarray(b[:2]);d=b-a;L=np.linalg.norm(d)
    u=d/L;n=np.array([-u[1],u[0]])
    return a,u,n,L


def facade_quad(m,a,u,n,x0,x1,y0,y1,depth=0.):
    if x1-x0<1e-4 or y1-y0<1e-4:
        return
    p=a+x0*u+depth*n;q=a+x1*u+depth*n
    quad(m,pt(p[0],y0,p[1]),pt(q[0],y0,q[1]),pt(q[0],y1,q[1]),pt(p[0],y1,p[1]))


def face_box(m,a,u,n,x,y,width,height,depth=.12,offset=.05):
    c=a+u*x+n*offset
    m.add_box(c[0],y,c[1],width,height,depth,yaw=math.atan2(u[1],u[0]),cap_bottom=True)


def recessed_window(wall,glass,trim,a,u,n,x0,x1,y0,y1,depth=.28,mullions=1):
    # Reveals connect true facade openings to glass set back from the wall.
    def p(x,y,d):
        g=a+u*x+n*d
        return pt(g[0],y,g[1])
    for x,flip in ((x0,False),(x1,True)):
        q=[p(x,y0,0),p(x,y0,-depth),p(x,y1,-depth),p(x,y1,0)]
        quad(wall,*(q[::-1] if flip else q))
    quad(wall,p(x0,y0,0),p(x1,y0,0),p(x1,y0,-depth),p(x0,y0,-depth))
    quad(wall,p(x1,y1,0),p(x0,y1,0),p(x0,y1,-depth),p(x1,y1,-depth))
    facade_quad(glass,a,u,n,x0+.025,x1-.025,y0+.03,y1-.03,-depth)
    ymid=(y0+y1)/2
    for x in np.linspace(x0,x1,mullions+2):
        face_box(trim,a,u,n,x,ymid,.07,y1-y0+.10,.10,-depth+.055)
    for y in (y0,y1):
        face_box(trim,a,u,n,(x0+x1)/2,y,x1-x0+.11,.08,.12,-depth+.05)
    if y1-y0>1.6:
        face_box(trim,a,u,n,(x0+x1)/2,ymid,x1-x0,.045,.075,-depth+.055)


def rect_bays(wall,glass,trim,a,b,y0,y1,rows,spacing,ratio=.64,depth=.27,clapboard=False):
    a,u,n,L=edge(a,b)
    if L<1.6:
        facade_quad(wall,a,u,n,0,L,y0,y1);return
    nx=max(1,round(L/spacing))
    for i in range(nx):
        x0=i*L/nx;x1=(i+1)*L/nx
        for j in range(rows):
            z0=y0+j*(y1-y0)/rows;z1=y0+(j+1)*(y1-y0)/rows
            wl=(x1-x0)*ratio;left=(x0+x1-wl)/2;right=left+wl
            bot=z0+.25*(z1-z0);top=z1-.17*(z1-z0)
            for v in [(x0,left,z0,z1),(right,x1,z0,z1),(left,right,z0,bot),(left,right,top,z1)]:
                facade_quad(wall,a,u,n,*v)
            recessed_window(wall,glass,trim,a,u,n,left,right,bot,top,depth,mullions=1)
            if clapboard:
                # Actual shallow lapped boards on the solid lower/upper patches.
                for yy in np.arange(z0+.13,z1,.23):
                    if bot<yy<top:
                        for ll,rr in ((x0,left),(right,x1)):
                            face_box(wall,a,u,n,(ll+rr)/2,yy,rr-ll,.025,.065,.037)
                    else:
                        face_box(wall,a,u,n,(x0+x1)/2,yy,x1-x0,.025,.065,.037)


def box_roof(m, rings, y0, y1, overhang=.25):
    r=rings[0].copy();xy=r[:,:2];center=np.mean(xy,axis=0)
    d=xy-center;xy+=d/np.maximum(1,np.linalg.norm(d,axis=1)[:,None])*overhang
    ring_band(m,[r],y0,y1);roof_cap(m,[r],y1);roof_cap(m,[r],y0,bottom=True)


def rectangle_axes(r):
    xy=np.asarray(Polygon(r[:,:2]).minimum_rotated_rectangle.exterior.coords[:4])
    e=np.roll(xy,-1,axis=0)-xy
    k=int(np.argmax(np.linalg.norm(e,axis=1)))
    u=e[k]/np.linalg.norm(e[k]);v=np.array([-u[1],u[0]])
    origin=xy.mean(axis=0)
    return origin,u,v


def roundhouse(part):
    ground=material('mat_concrete_architectural',(.72,.61,.49),metallic=.0)
    stucco=material('mat_stone_travertine_warm',(.91,.80,.64),metallic=.0)
    orange=material('mat_metal_anodized_silver',(.71,.12,.055),metallic=.32)
    dark=material('mat_metal_anodized_silver',(.16,.12,.085),metallic=.3)
    glass=material('mat_glass_clear_structural',(.64,.75,.77),roughness=.8)
    warm=plain('round-house-window-lamps',(1.,.69,.36),(.63,.36,.11),metallic=0)
    rings=polygon_rings(part)
    floor=1.0;skirt(ground,rings,floor)
    radius=9.0
    deck_y=floor+1.35
    stucco.add_cylinder(0,floor,0,7.65,7.65,deck_y-floor,96,cap_top=True)
    orange.add_cylinder(0,deck_y-.23,0,radius-.25,radius-.25,.22,100)
    count=56
    # The west side facing the toll plaza is mostly solid; the remaining
    # three quarters form the continuous picture-window band.
    for k in range(count):
        t0=2*math.pi*k/count;t1=2*math.pi*(k+1)/count
        a=[7.6*math.cos(t0),7.6*math.sin(t0)]
        b=[7.6*math.cos(t1),7.6*math.sin(t1)]
        x,u,n,L=edge(b,a) # clockwise exterior
        west=(math.cos((t0+t1)/2)<-.74)
        if west:
            facade_quad(stucco,x,u,n,0,L,deck_y,deck_y+2.95)
            if k%3==0: face_box(stucco,x,u,n,L/2,deck_y+.95,.55,1.8,.16)
        else:
            facade_quad(stucco,x,u,n,0,L,deck_y,deck_y+.35)
            facade_quad(stucco,x,u,n,0,L,deck_y+2.57,deck_y+2.95)
            recessed_window(stucco,glass,orange,x,u,n,.045,L-.045,deck_y+.35,deck_y+2.57,.19,0)
            if k%7==0:face_box(warm,x,u,n,L/2,deck_y+2.40,.20,.07,.08,-.12)
        p0=pt((radius-.4)*math.cos(t0),deck_y+1.1,(radius-.4)*math.sin(t0))
        p1=pt((radius-.4)*math.cos(t1),deck_y+1.1,(radius-.4)*math.sin(t1))
        if not west:
            orange.add_tube(p0,p1,.045,6)
            orange.add_tube(p0,p0-[0,1.1,0],.035,5)
            orange.add_tube(p0-[0,.62,0],p1-[0,.62,0],.029,5)
        # Radial exposed cantilever joists.
        dark.add_tube(pt(7.45*math.cos(t0),deck_y+2.92,7.45*math.sin(t0)),
                      pt(8.95*math.cos(t0),deck_y+2.92,8.95*math.sin(t0)),.07,4)
    dark.add_cylinder(0,deck_y+2.96,0,radius,radius,.22,112)
    orange.add_cylinder(0,deck_y+3.16,0,radius,radius,.12,112)
    # Raised western roof sector and semicircular ventilation curb.
    cap=np.array([[-3.15,-4.25],[-3.15,4.25],*[(7.9*math.cos(t),7.9*math.sin(t)) for t in np.linspace(math.radians(147),math.radians(213),17)]])
    r=np.column_stack((cap,np.zeros(len(cap))))
    if np.sum(cap[:,0]*np.roll(cap[:,1],-1)-cap[:,1]*np.roll(cap[:,0],-1))>0:r=r[::-1]
    ring_band(stucco,[r],deck_y+3.28,deck_y+4.3)
    box_roof(orange,[r],deck_y+4.3,deck_y+4.47,.17)
    for z in [-2.8,-1.4,0,1.4,2.8]:
        dark.add_box(-3.04,deck_y+3.82,z,.14,.38,.88)
    # Front terrace access stair from the south-east; guard posts at the stairs.
    for j in range(9):
        stair_y=deck_y-(j+.5)*.18
        z=7.9+(j+.5)*.31
        ground.add_box(3.8,stair_y-.10,z,2.2,.20,.34)
        for x in (2.64,4.96):
            orange.add_box(x,stair_y+.45,z,.06,.9,.06)
    return [ground,stucco,orange,dark,glass,warm]


def welcome(part):
    concrete=material('mat_concrete_architectural',(.68,.67,.60),metallic=0)
    orange=material('mat_metal_anodized_silver',(.72,.145,.064),metallic=.27)
    dark=material('mat_metal_anodized_silver',(.13,.19,.20))
    glass=material('mat_glass_clear_structural',(.61,.75,.71),roughness=.73)
    warm=plain('welcome-center-lamps',(1,.82,.50),(.70,.48,.18))
    rings=polygon_rings(part);r=rings[0]
    floor=.15;skirt(concrete,rings,floor)
    center,u,v=rectangle_axes(r)
    # The plaza-facing southwest glass front wraps to the north-facing end.
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        x,d,n,L=edge(a,b)
        if L>2 and (n[0]<.30 or n[1]<-.5):
            rect_bays(orange,glass,dark,a,b,floor,3.18,1,1.65,.91,.20)
        else:
            facade_quad(orange,x,d,n,0,L,floor,3.18)
            for xx in np.arange(.25,L,.69):face_box(dark,x,d,n,xx,1.65,.017,3.0,.055,.034)
    box_roof(orange,rings,3.18,4.35,.22)
    roof_cap(concrete,rings,4.36)
    # Raised clerestory with a wide orange canopy: position and shape seen in
    # the 2012 plaza photograph and 2024 ground photographs.
    su=max(abs((r[:,:2]-center)@u));sv=max(abs((r[:,:2]-center)@v))
    c=center+.22*sv*v
    q=np.array([c-u*su*.73-v*sv*.44,c+u*su*.73-v*sv*.44,
                c+u*su*.73+v*sv*.44,c-u*su*.73+v*sv*.44])
    rr=np.column_stack((q,np.zeros(4)))
    if np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1))>0:rr=rr[::-1]
    for a,b in zip(rr,np.roll(rr,-1,axis=0)):
        rect_bays(orange,glass,dark,a,b,4.35,5.0,1,1.50,.91,.12)
    box_roof(orange,[rr],5.0,5.27,.55)
    for k in range(9):
        c=center+u*((k-4)*1.45)
        dark.add_box(c[0],4.45,c[1],.35,.25,.55)
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        x,d,n,L=edge(a,b)
        if L>6 and n[0]<.30:
            for xx in np.arange(.8,L-.65,2.0):
                face_box(warm,x,d,n,xx,3.05,.22,.08,.09,-.13)
    return [concrete,orange,dark,glass,warm]


def bridge_cafe(part):
    stucco=material('mat_stone_travertine_warm',(.90,.82,.68),metallic=0)
    dark=material('mat_metal_anodized_silver',(.20,.22,.22),metallic=.35)
    orange=material('mat_metal_anodized_silver',(.68,.16,.08))
    glass=material('mat_glass_clear_structural',(.58,.70,.73))
    base=material('mat_concrete_architectural',(.62,.61,.54))
    warm=plain('cafe-interior-lamps',(1,.76,.43),(.88,.55,.19))
    rings=polygon_rings(part);r=rings[0];skirt(base,rings,.04)
    # The public-domain Highsmith photograph shows uninterrupted front picture
    # windows, red transoms, a broad rounded overhang and an upper crown.
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        x,u,n,L=edge(a,b)
        if n[0]>.20 and L>.42:
            nx=max(1,round(L/.76))
            for i in range(nx):
                x0=i*L/nx;x1=(i+1)*L/nx
                facade_quad(stucco,x,u,n,x0,x1,.04,.65)
                facade_quad(stucco,x,u,n,x0,x1,2.6,2.83)
                if x1-x0>.17:
                    recessed_window(stucco,glass,orange,x,u,n,x0+.04,x1-.04,.65,2.60,.19,0)
                for yy in (1.30,1.94,2.38):
                    face_box(orange,x,u,n,(x0+x1)/2,yy,x1-x0,.065,.14,-.10)
                face_box(orange,x,u,n,x0+.035,1.65,.078,2.02,.185,-.07)
        else:
            facade_quad(stucco,x,u,n,0,L,.04,2.83)
        for yy in (.17,.64,2.72,2.85,3.02,3.14):
            face_box(orange,x,u,n,L/2,yy,L,.054,.19,.08)
        # Dense exposed underside joists and the red stepped canopy band.
        for xx in np.arange(.12,L,.32):
            face_box(dark,x,u,n,xx,2.96,.045,.065,.63,.29)
        if L>2.5 and n[0]>-.2:
            for xx in np.arange(.3,L,.75):
                face_box(warm,x,u,n,xx,2.72,.14,.075,.07,.09)
    box_roof(orange,rings,2.83,3.18,.46)
    box_roof(stucco,rings,3.18,3.30,.29)
    roof_cap(base,rings,3.31)
    # Raised secondary roof, with round louvered vents in the cream band.
    center,u,v=rectangle_axes(r)
    quarter=center+.45*v
    q=np.array([quarter-u*3.4-v*1.5,quarter+u*3.4-v*1.5,
                quarter+u*3.4+v*1.5,quarter-u*3.4+v*1.5])
    rr=np.column_stack((q,np.zeros(4)))
    if np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1))>0:rr=rr[::-1]
    ring_band(stucco,[rr],3.31,4.12)
    box_roof(orange,[rr],4.12,4.31,.23)
    box_roof(stucco,[rr],4.31,4.37,.08)
    for a,b in zip(rr,np.roll(rr,-1,axis=0)):
        x,u,n,L=edge(a,b)
        if L<3.5:continue
        for xx in (L*.27,L*.73):
            def pp(cy,rad,aa):
                p=x+u*(xx+rad*math.cos(aa))+n*.035
                return pt(p[0],cy+rad*math.sin(aa),p[1])
            for k in range(24):
                t0=2*math.pi*k/24;t1=2*math.pi*(k+1)/24
                orange.add_tube(pp(3.73,.25,t0),pp(3.73,.25,t1),.035,6)
            for dy in np.arange(-.19,.20,.045):
                w=2*math.sqrt(max(.002,.225**2-dy**2))
                face_box(dark,x,u,n,xx,3.73+dy,w,.028,.09,.023)
    return [stucco,dark,orange,glass,base,warm]

def administration(part):
    stucco=material('mat_stone_travertine_warm',(.88,.79,.64),metallic=0)
    foundation=material('mat_concrete_architectural',(.68,.64,.53),metallic=0)
    fascia=material('mat_metal_anodized_silver',(.73,.24,.13),metallic=.3)
    silver=material('mat_metal_anodized_silver',(.73,.75,.72),metallic=.55)
    glass=material('mat_glass_clear_structural',(.40,.55,.58))
    dark=plain('garage-steel',(.30,.31,.30),metallic=.45)
    lamps=plain('administration-door-lamps',(1,.75,.45),(.50,.32,.13))
    rings=polygon_rings(part);r=rings[0]
    skirt(foundation,rings,.15)
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        x,u,n,L=edge(a,b)
        if n[0]<-.25 and L>9:
            # Larger west-side service bays; upper windows are independent.
            rect_bays(stucco,dark,silver,a,b,.15,3.05,1,4.8,.78,.38)
        else:
            rect_bays(stucco,glass,silver,a,b,.15,3.05,1,3.6,.65,.35)
        rect_bays(stucco,glass,silver,a,b,3.05,6.15,1,3.0,.72,.30)
        face_box(fascia,x,u,n,L/2,3.06,L,.16,.24,.10)
        if L>6 and n[0]>.0:
            # Characteristic shallow mini-balconies beneath the vertical
            # sliding windows added during the 1965 alteration.
            count=max(1,round(L/3.0))
            for i in range(count):
                xx=(i+.5)*L/count;w=min(2.4,L/count*.80)
                face_box(foundation,x,u,n,xx,3.15,w,.16,.60,.31)
                face_box(silver,x,u,n,xx,3.73,w,.055,.065,.59)
                for xxx in np.linspace(xx-w/2,xx+w/2,6):
                    face_box(silver,x,u,n,xxx,3.43,.034,.62,.034,.59)
        if L>7:
            for xx in np.arange(.9,L-.7,6.8):
                face_box(lamps,x,u,n,xx,2.72,.20,.18,.12,.10)
    box_roof(stucco,rings,6.15,6.52,.65)
    roof_cap(foundation,rings,6.53)
    center,u,v=rectangle_axes(r)
    for i in range(-3,4):
        q=center+u*i*9
        if Polygon(r[:,:2]).contains(__import__('shapely').geometry.Point(*q)):
            silver.add_box(q[0],6.88,q[1],1.7,.66,1.2,yaw=math.atan2(u[1],u[0]))
            for j in range(4):silver.add_box(q[0]+v[0]*j*.12,7.25,q[1]+v[1]*j*.12,1.4,.07,.07,yaw=math.atan2(u[1],u[0]))
    # Toll canopy and eight small toll/island booth footprints are
    # integrated into the Administration and Maintenance complex, as in
    # the documented toll plaza. Their surveyed footprint records remain
    # in the base inventory and are cut out only at LoD3.
    for j,c in enumerate(part.get('tollPlaza',[])):
        rr=polygon_rings(c);r0=rr[0]
        floor=max(-.4,float(np.median(r0[:,2])))
        if j==0:
            # Overhead canopy supported by the red toll booth piers.
            box_roof(fascia,rr,floor+5.2,floor+5.67,.08)
            roof_cap(foundation,rr,floor+5.7)
            for a,b in zip(r0,np.roll(r0,-1,axis=0)):
                q,u,n,L=edge(a,b)
                for xx in np.arange(.5,L-.2,2.0):
                    face_box(silver,q,u,n,xx,floor+5.18,.10,.14,.35,.08)
        else:
            skirt(foundation,rr,floor)
            for a,b in zip(r0,np.roll(r0,-1,axis=0)):
                rect_bays(stucco,glass,fascia,a,b,floor,floor+2.65,1,1.0,.76,.15)
            box_roof(fascia,rr,floor+2.65,floor+2.82,.07)
            c0,u,v=rectangle_axes(r0)
            fascia.add_box(c0[0],floor+4.05,c0[1],.38,2.45,.38)
            dark.add_box(c0[0],floor+5.92,c0[1],1.85,.60,.22,yaw=math.atan2(u[1],u[0]))
    return [stucco,foundation,fascia,silver,glass,dark,lamps]


def warming(part):
    siding=material('mat_concrete_architectural',(.93,.88,.76),metallic=0,roughness=.9)
    stone=material('mat_stone_granite_plaza',(.72,.68,.57),metallic=0)
    roof=material('mat_roof_clay_tile_jiangnan',(.77,.22,.10),metallic=0)
    trim=material('mat_metal_anodized_silver',(.83,.80,.70),metallic=.15)
    glass=material('mat_glass_clear_structural',(.53,.65,.65),roughness=.85)
    dark=plain('warming-hut-trim',(.17,.25,.24),metallic=.05)
    lamps=plain('warming-hut-door-lamps',(1,.78,.44),(.68,.42,.15))
    rings=polygon_rings(part);r=rings[0];skirt(stone,rings,.10)
    # The cadastral line divides the straight gable into two collinear
    # segments. Merge only geometric subdivisions for the façade layout.
    keep=[]
    for i,c in enumerate(r):
        a=r[i-1][:2];b=r[(i+1)%len(r)][:2]
        u0=c[:2]-a;u1=b-c[:2]
        if np.dot(u0,u1)/(np.linalg.norm(u0)*np.linalg.norm(u1))<.9995:
            keep.append(c)
    wall_ring=np.array(keep)
    center,u,v=rectangle_axes(r)
    span=max(abs((r[:,:2]-center)@v))
    eave=4.45
    def ridge(x,z):
        return eave+2.65*(1-min(1,abs((np.array([x,z])-center)@v)/max(span,.01)))
    for a,b in zip(wall_ring,np.roll(wall_ring,-1,axis=0)):
        q,d,n,L=edge(a,b)
        if 8<L<12 and n[0]>.75:
            # 2018 east-gable photo: one wide centered double door, one
            # flanking divided sash, one narrow service door, upper sash.
            openings=[(L*.12,L*.28,.68,2.65,'glass'),
                      (L*.35,L*.65,.10,2.86,'door'),
                      (L*.76,L*.88,.10,2.55,'door'),
                      (L*.44,L*.56,3.30,4.22,'glass')]
            ys=sorted({.10,eave,*[v for o in openings for v in o[2:4]]})
            for y0,y1 in zip(ys,ys[1:]):
                occupied=sorted((l,rgt) for l,rgt,lo,hi,kind in openings if lo<y1-.001 and hi>y0+.001)
                x0=0.
                for x1,x2 in [*occupied,(L,L)]:
                    facade_quad(siding,q,d,n,x0,x1,y0,y1)
                    for yy in np.arange(y0+.13,y1,.235):
                        if x1>x0+.02:face_box(siding,q,d,n,(x0+x1)/2,yy,x1-x0,.026,.065,.04)
                    x0=x2
            for l,rgt,lo,hi,kind in openings:
                if kind=='glass':
                    recessed_window(siding,glass,trim,q,d,n,l,rgt,lo,hi,.25,1)
                else:
                    recessed_window(siding,siding,trim,q,d,n,l,rgt,lo,hi,.20,0)
                    face_box(trim,q,d,n,(l+rgt)/2,(lo+hi)/2,.07,hi-lo,.07,-.13)
                    for x0 in np.arange(l+.17,rgt,.19):
                        face_box(siding,q,d,n,x0,(lo+hi)/2,.026,hi-lo,.045,-.15)
                    face_box(dark,q,d,n,(l+rgt)/2+.11,lo+.94,.07,.18,.07,-.08)
            face_box(dark,q,d,n,L*.50,3.02,2.0,.13,.09,.07)
            face_box(lamps,q,d,n,L*.50,3.20,.25,.13,.32,.32)
        else:
            rect_bays(siding,glass,trim,a,b,.10,eave,2 if L>8 else 1,4.65,.42,.25,True)
        # Fill the triangular gable above each edge, keeping the roof axis
        # aligned to the long surveyed footprint. Facet at the ridge if needed.
        for ss in np.linspace(0,L,max(2,round(L/.75))+1)[:-1]:
            ee=min(L,ss+L/max(2,round(L/.75)))
            p=q+d*ss;t=q+d*ee
            ya=ridge(*p);yb=ridge(*t)
            if max(ya,yb)>eave+.01:
                vv=[pt(*[p[0],eave,p[1]]),pt(t[0],eave,t[1]),pt(t[0],yb,t[1]),pt(p[0],ya,p[1])]
                if min(ya,yb)>eave+.01:quad(siding,*vv)
                elif ya>eave+.01:siding.add_mesh(np.array([vv[0],vv[1],vv[3]]),np.array([0,1,2]))
                elif yb>eave+.01:siding.add_mesh(np.array(vv[:3]),np.array([0,1,2]))
    # Roof surfaces explicitly split along ridge (triangular polygon roofs).
    su=max(abs((r[:,:2]-center)@u))+.30;sv=span+.36
    def rr(x,t,y):g=center+u*x+v*t;return pt(g[0],y,g[1])
    for sign in (-1,1):
        verts=[rr(-su,0,eave+2.65),rr(su,0,eave+2.65),rr(su,sign*sv,eave-.02),rr(-su,sign*sv,eave-.02)]
        if np.cross(verts[1]-verts[0],verts[3]-verts[0])[1]<0:verts=verts[::-1]
        quad(roof,*verts)
        # Standing roof seam relief along the sloping sheets.
        for xx in np.arange(-su,su+.1,.65):roof.add_tube(rr(xx,0,eave+2.70),rr(xx,sign*sv,eave+.03),.026,4)
        trim.add_tube(rr(-su,sign*sv,eave-.02),rr(su,sign*sv,eave-.02),.075,6)
        for x in (-su,su):trim.add_tube(rr(x,0,eave+2.65),rr(x,sign*sv,eave-.02),.06,5)
    roof.add_tube(rr(-su,0,eave+2.69),rr(su,0,eave+2.69),.13,8)
    return [siding,stone,roof,trim,glass,dark,lamps]


def arch_opening(brick,stone,shadow,a,u,n,left,right,bottom,spring,top,depth):
    """Actual shaped masonry voussoirs, jambs and recessed inner surfaces."""
    width=right-left; radius=width/2; mid=(left+right)/2
    def p(x,y,d):
        g=a+u*x+n*d
        return pt(g[0],y,g[1])
    steps=12
    angles=np.linspace(0,math.pi,steps+1)
    xs=mid+radius*np.cos(angles);ys=spring+radius*np.sin(angles)
    facade_quad(brick,a,u,n,left,right,bottom,spring,-depth)
    # Arch back is real curved infill at the recessed room wall, in shadow.
    center=p(mid,spring,-depth)
    for i in range(steps):
        v=[center,p(xs[i],ys[i],-depth),p(xs[i+1],ys[i+1],-depth)]
        if np.dot(np.cross(v[1]-v[0],v[2]-v[0]),pt(n[0],0,n[1]))<0:v=v[::-1]
        shadow.add_mesh(np.array(v),np.array([0,1,2]))
        # Thick radial reveals and individual slightly offset arch bricks.
        quad(brick,p(xs[i],ys[i],0),p(xs[i+1],ys[i+1],0),p(xs[i+1],ys[i+1],-depth),p(xs[i],ys[i],-depth))
        t0=angles[i]+.005;t1=angles[i+1]-.005
        ri=radius+.018;ro=radius+.24
        q=[p(mid+ri*math.cos(t0),spring+ri*math.sin(t0),.03),
           p(mid+ro*math.cos(t0),spring+ro*math.sin(t0),.03),
           p(mid+ro*math.cos(t1),spring+ro*math.sin(t1),.03),
           p(mid+ri*math.cos(t1),spring+ri*math.sin(t1),.03)]
        if np.dot(np.cross(q[1]-q[0],q[2]-q[0]),pt(n[0],0,n[1]))<0:q=q[::-1]
        quad(brick,*q)
        # Fill above the inner arc without covering the void.
        x0=min(xs[i],xs[i+1]);x1=max(xs[i],xs[i+1]);y0=ys[i+1] if xs[i+1]<xs[i] else ys[i]
        y1=ys[i] if xs[i+1]<xs[i] else ys[i+1]
        q=[p(x0,y0,0),p(x1,y1,0),p(x1,top,0),p(x0,top,0)]
        if min(top-y0,top-y1)>.015:quad(brick,*q)
    for x in (left,right):
        quad(stone,p(x,bottom,0),p(x,bottom,-depth),p(x,spring,-depth),p(x,spring,0))
    quad(stone,p(left,bottom,0),p(right,bottom,0),p(right,bottom,-depth),p(left,bottom,-depth))


def fort_point(part):
    brick=material('mat_stone_travertine_warm',(.48,.21,.13),metallic=0,roughness=.90)
    brick_dark=material('mat_stone_travertine_warm',(.29,.12,.08),metallic=0)
    granite=material('mat_stone_granite_plaza',(.72,.66,.54),metallic=0)
    foundation=material('mat_concrete_architectural',(.50,.43,.34),metallic=0)
    roof=material('mat_concrete_architectural',(.65,.58,.47),metallic=0)
    steel=material('mat_metal_anodized_silver',(.17,.19,.17),metallic=.45)
    lamp=plain('fort-point-lamps',(1,.71,.36),(.30,.17,.06))
    dark=plain('fort-point-deep-room',(.095,.07,.055),metallic=0)
    rings=polygon_rings(part);outer,inner=rings
    floor=.20;skirt(foundation,rings,floor)
    # Three masonry casemate tiers around the open parade court. The exterior
    # apertures are narrow gun embrasures; the courtyard bays are high arches.
    for is_inner,r in ((False,outer),(True,inner)):
        for a,b in zip(r,np.roll(r,-1,axis=0)):
            x,u,n,L=edge(a,b)
            if L<1.1:
                facade_quad(brick,x,u,n,0,L,floor,14.0);continue
            rows=3;nx=max(1,round(L/(4.55 if is_inner else 4.0)))
            for i in range(nx):
                x0=i*L/nx;x1=(i+1)*L/nx;mid=(x0+x1)/2
                for j in range(rows):
                    y0=floor+j*4.23;y1=floor+(j+1)*4.23
                    wid=min((x1-x0)*.74,3.15) if is_inner else min(.70,L/nx*.34)
                    left=mid-wid/2;right=mid+wid/2
                    bot=y0+.20;top=y1-.20
                    facade_quad(brick,x,u,n,x0,left,y0,y1)
                    facade_quad(brick,x,u,n,right,x1,y0,y1)
                    facade_quad(granite if j==0 else brick,x,u,n,left,right,y0,bot)
                    if is_inner and wid>.5:
                        spring=min(y1-1.78, y1-.36-wid/2)
                        arch_opening(brick,granite,dark,x,u,n,left,right,bot,spring,y1,.95)
                        # Shallow projecting granite piers support the arcade.
                        face_box(granite if j==0 else brick,x,u,n,x0+.09,(y0+y1)/2,.22,y1-y0,.23,.08)
                    else:
                        bot=y0+1.05;top=y0+2.95
                        facade_quad(brick,x,u,n,left,right,y0+.20,bot)
                        facade_quad(brick,x,u,n,left,right,top,y1)
                        recessed_window(brick,dark,granite,x,u,n,left,right,bot,top,.54,0)
                    # Stringcourses and individual brick joints at each bay.
                    face_box(granite if is_inner else brick_dark,x,u,n,mid,y1-.07,x1-x0,.15,.19,.075)
                    for yy in np.arange(y0+.23,y1-.14,.54):
                        side=(left-x0)*.91
                        if side>.08:
                            facade_quad(brick_dark,x,u,n,x0,x0+side,yy,yy+.03,.025)
                        side=(x1-right)*.91
                        if side>.08:facade_quad(brick_dark,x,u,n,x1-side,x1,yy,yy+.03,.025)
            facade_quad(brick,x,u,n,0,L,12.89,14.10)
            face_box(granite,x,u,n,L/2,13.05,L,.25,.28,.11)
            face_box(granite,x,u,n,L/2,14.08,L,.24,.37,.12)
            if is_inner:
                for xx in np.arange(.4,L,.95):
                    face_box(steel,x,u,n,xx,14.58,.045,.88,.055,.10)
                face_box(steel,x,u,n,L/2,15.0,L,.055,.065,.10)
                for xx in np.arange(1.8,L-1,7.8):
                    face_box(lamp,x,u,n,xx,4.1,.15,.12,.13,-.25)
    roof_cap(roof,rings,14.02)
    courtyard=Polygon(inner[:,:2]);r=inner[::-1].copy()
    roof_cap(granite,[r],floor+.025)
    # Raised gun emplacements visible in the aerial survey, built inside the
    # parapet rather than added as detached generic roof boxes.
    outerpoly=Polygon(outer[:,:2]);c=outerpoly.centroid
    for a,b in zip(outer,np.roll(outer,-1,axis=0)):
        x,u,n,L=edge(a,b)
        for k in np.arange(4,L-3,7.0):
            q=x+u*k-n*3.25
            if outerpoly.contains(__import__('shapely').geometry.Point(*q)) and not courtyard.contains(__import__('shapely').geometry.Point(*q)):
                roof.add_cylinder(q[0],14.02,q[1],1.36,1.12,.32,24)
    # Corner observation posts and squat historic chimney caps.
    for a in outer[::max(1,len(outer)//6)]:
        q=(a[:2]*.88+np.array([c.x,c.y])*.12)
        if not courtyard.contains(__import__('shapely').geometry.Point(*q)):
            brick.add_box(q[0],14.40,q[1],1.25,.76,1.25)
            granite.add_box(q[0],14.84,q[1],1.46,.14,1.46)
    return [brick,brick_dark,granite,foundation,roof,steel,lamp,dark]


def bridge_roads(record):
    """Share exact measured profile with the city layers, preserving OSM IDs."""
    samples=record['profile']['samples']
    lat=np.array([s['lat'] for s in samples]);alt=np.array([s['altM'] for s in samples])
    def height(y):
        # The tiny south-end transition lies before the first classified deck
        # sample; extrapolate the first measured slope rather than flatten it.
        if y<lat[0]:return float(alt[0]+(y-lat[0])*(alt[1]-alt[0])/(lat[1]-lat[0]))
        if y>lat[-1]:return float(alt[-1]+(y-lat[-1])*(alt[-1]-alt[-2])/(lat[-1]-lat[-2]))
        return float(np.interp(y,lat,alt))
    decks={}
    for uid,w in record['roadWays'].items():
        points=sorted(w['points'],key=lambda p:p[1])
        a,b=points[0],points[-1]
        if w['bridge']!='yes' and b[1]<37.8080:
            continue
        decks[uid]={'start':[*a,height(a[1])],'end':[*b,height(b[1])],
                    'samples':[{'lat':s['lat'],'altM':s['altM']} for s in samples],
                    'source':'USGS CA_SanFrancisco_1_B23 (2023-04-20 classified lidar), Class 17 measured roadway elevation; NAVD88'}
    for item in decks.values():
        stations=item['samples'];extra=[]
        if item['start'][1]<stations[0]['lat']:
            extra.append({'lat':item['start'][1],'altM':item['start'][2]})
        if item['end'][1]>stations[-1]['lat']:
            extra.append({'lat':item['end'][1],'altM':item['end'][2]})
        item['samples']=sorted([*stations,*extra],key=lambda station:station['lat'])
    return decks,height


def bridge_mesh(record):
    # International Orange is a painted dielectric finish, not a polished
    # steel surface. Dedicated solid PBR paint colours prevent the silver
    # anodized texture and sky reflections from washing out the coating.
    steel=plain('ggb-international-orange-paint',(.53,.042,.010),metallic=.015,roughness=.89,emissive=(.043,.010,.003))
    steel_dark=plain('ggb-orange-shadowed-steel',(.36,.026,.008),metallic=.02,roughness=.91)
    steel_light=plain('ggb-orange-painted-flanges',(.62,.062,.017),metallic=.018,roughness=.86,emissive=(.052,.012,.004))
    concrete=material('mat_concrete_architectural',(.68,.63,.53),metallic=0)
    asphalt=material('mat_asphalt_road_lanes',(.91,.91,.85),metallic=0)
    path=material('mat_concrete_architectural',(.75,.65,.52),metallic=0)
    amber=plain('ggb-road-lamps',(1,.72,.30),(1,.52,.12),metallic=0)
    red=plain('ggb-obstruction-lamps',(1,.14,.03),(1,.035,.008),metallic=0)
    ivory=plain('ggb-deck-barrier',(.82,.75,.57),metallic=0)
    net=material('mat_metal_anodized_silver',(.36,.39,.36),metallic=.70,roughness=.9,double_sided=True)
    rail_infill=plain('ggb-int-orange-balusters',(.52,.042,.012),metallic=.02,roughness=.88,double_sided=True)
    nav_green=plain('ggb-navigation-green',(0.15,.82,.34),(.02,.072,.004))
    nav_white=plain('ggb-navigation-white',(.92,.94,.87),(.031,.031,.031))
    decks,height=bridge_roads(record)
    # Average the mapped carriageway centre-lines. Each carriageway is a
    # monotonic series in latitude through both main towers and the approaches.
    lanes={}
    for direction in ('yes','no'):
        p={}
        for w in record['roadWays'].values():
            if w['toll']==direction:
                for lon,lat in w['points']:p[lat]=lon
        a=np.array(sorted(p.items()))
        lanes[direction]=a
    start=37.808025;end=37.8323187
    latitudes=np.linspace(start,end,401)
    points=[]
    ax,az=M.to_xz(record['lon'],record['lat'])
    for lat in latitudes:
        lon=float(np.mean([np.interp(lat,a[:,0],a[:,1]) for a in lanes.values()]))
        x,z=M.to_xz(lon,lat);points.append([x-ax,z-az])
    points=np.array(points)
    ds=np.linalg.norm(np.diff(points,axis=0),axis=1)
    station=np.concatenate(([0.],np.cumsum(ds)))
    length=float(station[-1])
    def s_at(lat):
        return float(np.interp(lat,latitudes,station))
    def pos(s):
        return np.array([np.interp(s,station,points[:,0]),np.interp(s,station,points[:,1])])
    def altitude(s):
        return height(float(np.interp(s,station,latitudes)))-WATER+.09
    def basis(s):
        d=pos(min(length,s+.5))-pos(max(0,s-.5));d/=np.linalg.norm(d)
        return np.array([-d[1],d[0]]),d
    def P(s,t,y):
        v,_=basis(s);q=pos(s)+t*v
        return pt(q[0],y,q[1])
    def local_box(m,s,t,y,w,h,l):
        v,d=basis(s);q=P(s,t,y)
        m.add_box(q[0],q[1],q[2],w,h,l,yaw=math.atan2(v[1],v[0]),cap_bottom=True)
    def member(m,a,b,w):
        if np.linalg.norm(a-b)>.04:m.add_tube(a,b,w,4)
    def profile_member(m,a,b,width,depth):
        # Real rolled I section: recessed web and two broad flanges. Each
        # longitudinal face is independent and has exact sharp normals.
        a=np.asarray(a);b=np.asarray(b);d=b-a;L=np.linalg.norm(d)
        if L<.05:return
        u=d/L
        n=np.cross(u,np.array([0.,1.,0.]))
        if np.linalg.norm(n)<.01:n=np.cross(u,np.array([1.,0.,0.]))
        n/=np.linalg.norm(n);v=np.cross(u,n);v/=np.linalg.norm(v)
        hw=width/2;hh=depth/2;web=hw*.25;fl=hh*.2
        profile=[(-hw,-hh),(hw,-hh),(hw,-hh+fl),(web,-hh+fl),(web,hh-fl),
                 (hw,hh-fl),(hw,hh),(-hw,hh),(-hw,hh-fl),(-web,hh-fl),
                 (-web,-hh+fl),(-hw,-hh+fl)]
        pa=[a+n*x+v*y for x,y in profile];pb=[b+n*x+v*y for x,y in profile]
        for k in range(len(profile)):
            j=(k+1)%len(profile)
            quad(m,pa[k],pa[j],pb[j],pb[k],1.5)
    def thin_wire(m,a,b,width):
        # Coarse stainless-steel net wire as thin planar geometric strips;
        # structural cantilever brackets are still full three-dimensional.
        d=np.asarray(b)-a
        n=np.cross(d,np.array([0.,1.,0.]));L=np.linalg.norm(n)
        if L<.01:return
        n*=width/L/2
        quad(m,a-n,a+n,b+n,b-n,1.0)
    def rivet(center,normal,radius=.038):
        # Raised hexagonal/rounded heads, retained as small indexed geometry
        # rather than baked into a diffuse rivet pattern.
        n=np.asarray(normal,dtype=float);n/=np.linalg.norm(n)
        u=np.cross(n,[0.,1.,0.])
        if np.linalg.norm(u)<.01:u=np.cross(n,[1.,0.,0.])
        u/=np.linalg.norm(u);v=np.cross(n,u)
        p=[center+radius*(u*math.cos(t)+v*math.sin(t)) for t in np.linspace(0,2*math.pi,7)[:-1]]
        p.append(center+n*radius*.72)
        idx=[]
        for k in range(6):idx.extend([k,(k+1)%6,6])
        steel_light.add_mesh(np.array(p),np.array(idx,dtype=np.uint32))
    def ribbon(m,s0,s1,t0,t1,offset,texture_width=1):
        a=P(s0,t0,altitude(s0)+offset);b=P(s0,t1,altitude(s0)+offset)
        c=P(s1,t1,altitude(s1)+offset);d=P(s1,t0,altitude(s1)+offset)
        q=[a,b,c,d]
        if np.cross(b-a,d-a)[1]<0:q=q[::-1]
        m.add_quad(*q,(0,s0/16),(texture_width,s0/16),(texture_width,s1/16),(0,s1/16))
    tS=s_at(record['parts']['way/1330586852']['lat'])
    tN=s_at(record['parts']['way/1330832666']['lat'])
    southCable=tS-343.; northCable=tN+343.
    towerY=227.38
    sections=np.linspace(0,length,int(math.ceil(length/15.24))+1)
    for i,(s0,s1) in enumerate(zip(sections,sections[1:])):
        y0=altitude(s0);y1=altitude(s1)
        ribbon(asphalt,s0,s1,-9.45,9.45,0.02)
        for sign in (-1,1):
            a,b=sorted((sign*9.45,sign*13.55))
            ribbon(path,s0,s1,a,b,.16)
            # Continuous stiffening trusses, alternating diagonals, and
            # longitudinal lower chords under the orthotropic steel deck.
            x=sign*12.6
            profile_member(steel,P(s0,x,y0-.35),P(s1,x,y1-.35),.68,.92)
            member(steel_dark,P(s0,x,y0-7.7),P(s1,x,y1-7.7),.55)
            ss0,ss1=(s0,s1) if i%2==0 else (s1,s0)
            profile_member(steel,P(ss0,x,altitude(ss0)-7.65),P(ss1,x,altitude(ss1)-.45),.48,.62)
            member(steel_dark,P(s0,x,y0-.36),P(s0,x,y0-7.65),.31)
            # Pedestrian protective railing and road curb.
            member(steel_light,P(s0,sign*13.65,y0+1.42),P(s1,sign*13.65,y1+1.42),.075)
            member(steel,P(s0,sign*13.65,y0+.65),P(s1,sign*13.65,y1+.65),.035)
            for s in (s0,(s0+s1)/2):
                member(steel,P(s,sign*13.65,altitude(s)+.10),P(s,sign*13.65,altitude(s)+1.42),.050)
            # Painted vertical steel infill in the outer pedestrian rail,
            # plus the inner roadway separation rail. Use thin plate geometry
            # for the intermediate bars and solid section for main posts.
            for ss in np.linspace(s0,s1,14,endpoint=False):
                p0=P(ss,sign*13.63,altitude(ss)+.16)
                p1=P(ss,sign*13.63,altitude(ss)+1.39)
                _,d=basis(ss);delta=pt(d[0]*.027,0,d[1]*.027)
                quad(rail_infill,p0-delta,p0+delta,p1+delta,p1-delta)
            member(steel_light,P(s0,sign*9.48,y0+.65),P(s1,sign*9.48,y1+.65),.045)
            # Recently installed stainless-steel protective net system,
            # modelled as coarse wire geometry at scene scale.
            if southCable-250 < (s0+s1)/2 < northCable:
                t_inner=sign*13.6;t_outer=sign*19.7
                for offset in np.linspace(t_inner,t_outer,5):
                    thin_wire(net,P(s0,offset,y0-5.94),P(s1,offset,y1-5.94),.06)
                for ss in np.linspace(s0,s1,5):
                    thin_wire(net,P(ss,t_inner,altitude(ss)-5.94),P(ss,t_outer,altitude(ss)-5.94),.055)
                member(steel_dark,P(s0,t_inner,y0-6.1),P(s0,t_outer,y0-6.1),.12)
                member(steel_dark,P(s0,t_inner,y0-2.2),P(s0,t_outer,y0-6.1),.073)
            # A low warm deck light and the curved silhouette of its standards.
            if i%3==0:
                s=s0+2;y=altitude(s);t=sign*10.2
                member(steel,P(s,t,y),P(s,t,y+7),.13)
                member(steel,P(s,t,y+7),P(s,t-sign*.9,y+7.80),.095)
                local_box(amber,s,t-sign*.9,y+7.72,.35,.12,.58)
        local_box(steel,s0,0,y0-7.30,25.8,.66,.7)
        for t in (-6.3,6.3):
            member(steel_dark,P(s0,t,y0-.67),P(s1,t,y1-.67),.33)
        for t in (-8.9,8.9):
            member(steel,P(s0,t,y0-.72),P(s0,0,y0-7.2),.19)
        member(steel_dark,P(s0,-12.4,y0-7.40),P(s1,12.4,y1-7.4),.31)
        # Movable median barrier introduced in 2015.
        member(ivory,P(s0,0,y0+.38),P(s1,0,y1+.38),.20)
    # Main towers: two leg pairs braced by four Art Deco portal transoms.
    for index,s in enumerate((tS,tN)):
        deck=altitude(s)
        # OSM footprint of the pier is 42.7 x 20.3 m. A larger elliptic
        # fender surrounds the south pier (separate concrete protective wall).
        center=P(s,0,0);v,d=basis(s)
        yaw=math.atan2(v[1],v[0])
        concrete.add_box(center[0],.6,center[2],42,7.6,19.5,yaw=yaw,cap_bottom=True)
        if index==0:
            for k in range(72):
                a=2*math.pi*k/72;b=2*math.pi*(k+1)/72
                q0=P(s+30*math.sin(a),41*math.cos(a),2.45)
                q1=P(s+30*math.sin(b),41*math.cos(b),2.45)
                i0=P(s+26.7*math.sin(a),37.7*math.cos(a),2.6)
                i1=P(s+26.7*math.sin(b),37.7*math.cos(b),2.6)
                q0b=q0-[0,6.1,0];q1b=q1-[0,6.1,0]
                quad(concrete,q0b,q1b,q1,q0)
                quad(concrete,i1-[0,5.2,0],i0-[0,5.2,0],i0,i1)
                quad(concrete,q0,q1,i1,i0)
        # Tapered concrete tower base blocks with a clear upper plinth.
        for t in (-15.1,15.1):
            local_box(concrete,s,t,3.25,11.8,2.8,17.3)
            local_box(concrete,s,t,4.55,10.6,.7,16.3)
        # A submerged support follows the verified south footing depth.
        for t in (-15.1,15.1):
            local_box(concrete,s,t,-15.5 if index==0 else -6,11.3,37 if index==0 else 18,16.7)
            # Two tapered, stepped tower shafts (each base 10 x 16 m).
            sectionsY=[(deck-70,10.0,16.0),(deck-41,8.7,13.2),(deck+2,7.4,11.1),
                       (deck+45,6.8,9.6),(deck+91,6.3,8.9),(towerY-8,5.9,8.1),(towerY,5.4,7.6)]
            for (lo,w0,l0),(hi,w1,l1) in zip(sectionsY,sectionsY[1:]):
                if hi<6:continue
                lo=max(lo,4.4)
                lo_ring=[P(s+dz,t+dx,lo) for dx,dz in ((-w0/2,-l0/2),(w0/2,-l0/2),(w0/2,l0/2),(-w0/2,l0/2))]
                hi_ring=[P(s+dz,t+dx,hi) for dx,dz in ((-w1/2,-l1/2),(w1/2,-l1/2),(w1/2,l1/2),(-w1/2,l1/2))]
                for k in range(4):
                    aa,bb,cc,dd=lo_ring[k],lo_ring[(k+1)%4],hi_ring[(k+1)%4],hi_ring[k]
                    quad(steel,aa,bb,cc,dd)
                    normal=np.cross(bb-aa,dd-aa);normal/=np.linalg.norm(normal)
                    def surf(u,v):
                        return (aa*(1-u)+bb*u)*(1-v)+(dd*(1-u)+cc*u)*v
                    # Large fabricated box-column plates, their vertical
                    # overlapping seams and transverse splice plates.
                    for u0 in (.14,.50,.86):
                        du=.022/max(.2,np.linalg.norm(bb-aa))
                        quad(steel_dark,surf(u0-du,0)+normal*.033,surf(u0+du,0)+normal*.033,
                             surf(u0+du,1)+normal*.033,surf(u0-du,1)+normal*.033)
                    for yy in np.arange(lo+3.3,hi-.9,8.5):
                        vv=(yy-lo)/(hi-lo);dv=.042/(hi-lo)
                        quad(steel_dark,surf(0,vv-dv)+normal*.048,surf(1,vv-dv)+normal*.048,
                             surf(1,vv+dv)+normal*.048,surf(0,vv+dv)+normal*.048)
                    # Dense rivet samples around the deck and lower portal,
                    # sparser representative pattern high on the tower.
                    for uu in (.147,.507,.853):
                        lower=max(lo+.35,deck-2.5);upper=min(hi-.3,deck+15.0)
                        for yy in np.arange(lower,upper,.80 if k in (0,2) else 1.40):
                            rivet(surf(uu,(yy-lo)/(hi-lo))+normal*.047,normal,.042)
                    for yy in np.arange(lo+3.3,hi-.9,8.5):
                        for uu in (.147,.853):
                            rivet(surf(uu,(yy-lo)/(hi-lo))+normal*.047,normal,.042)
                # Deep corner angle seams and Art Deco setbacks.
                for a,b in zip(lo_ring,hi_ring):member(steel_light,a,b,.19)
            local_box(steel_dark,s,t,towerY-1.2,6.0,2.1,8.4)
            local_box(red,s,t,towerY+.42,.62,.38,.62)
        # Four Art Deco tower transoms: real boxed plate girders with
        # stepped portal haunches and repeating pressed chevron relief.
        for y,h in ((deck+36,8.5),(deck+77,8.3),(deck+116,7.4),(towerY-9,8.0)):
            local_box(steel,s,0,y,26.0,h,7.0)
            for front in (-1,1):
                face_s=s+front*3.51
                local_box(steel_light,face_s,0,y+h/2-.30,26.0,.58,.16)
                local_box(steel_light,face_s,0,y-h/2+.31,26.0,.60,.16)
                for xx in np.linspace(-10.6,10.6,11):
                    # Pressed diagonal/ridge-shaped Art Deco panels
                    a=P(face_s,xx-.77,y-h*.29);b=P(face_s,xx+.77,y-h*.29)
                    c=P(face_s,xx+.77,y+h*.31);d=P(face_s,xx-.77,y+h*.31)
                    ridge=P(face_s+front*.56,xx+.22,y)
                    for u,v in ((a,b),(b,c),(c,d),(d,a)):
                        vv=[u,v,ridge]
                        direction=basis(s)[1]*front
                        if np.dot(np.cross(vv[1]-vv[0],vv[2]-vv[0]),pt(direction[0],0,direction[1]))<0:vv=vv[::-1]
                        steel_light.add_mesh(np.array(vv),np.array([0,1,2]))
                    for k in (-1,1):
                        for yy in (y-h*.40,y+h*.40):
                            rv=P(face_s+front*.11,xx+k*.65,yy)
                            rivet(rv,pt(*[basis(s)[1][0]*front,0,basis(s)[1][1]*front]),.055)
                # Stepped/mitred portal knee plates at both lower corners,
                # built as nested extrusions with the observed Art Deco shape.
                for sign in (-1,1):
                    for level in range(3):
                        zface=face_s+front*(.08+.21*level)
                        leg=sign*(12.7-level*.18)
                        inward=sign*(6.9-level*1.22)
                        low=y-h/2-(7.0-level*1.8)
                        top=y-h/2+.75-level*.18
                        vv=[P(zface,leg,low),P(zface,leg,top),
                            P(zface,inward,top),P(zface,inward+sign*.95,top-1.15)]
                        direction=basis(s)[1]*front
                        if np.dot(np.cross(vv[1]-vv[0],vv[2]-vv[0]),pt(direction[0],0,direction[1]))<0:vv=vv[::-1]
                        quad(steel if level==0 else steel_dark if level==1 else steel_light,*vv)
            # Small external service ledges and safety rail at each tower level.
            for t in (-15.1,15.1):
                local_box(steel_dark,s,t,y-h/2-.34,8.3,.24,8.8)
                for xx in (-3.8,3.8):
                    for dz in (-4.2,4.2):
                        member(steel_dark,P(s+dz,t+xx,y-h/2-.20),P(s+dz,t+xx,y-h/2+.85),.043)
                for sg in (-1,1):
                    member(steel_dark,P(s-4.15,t+sg*3.8,y-h/2+.85),P(s+4.15,t+sg*3.8,y-h/2+.85),.045)
        # Open, X-braced tower underframe below the traffic deck.
        for lo,hi in ((7.0,deck*.48),(deck*.48,deck-6)):
            for sign in (-1,1):
                profile_member(steel,P(s-2.5,sign*12.8,lo),P(s-2.5,-sign*12.8,hi),1.5,1.8)
                profile_member(steel,P(s+2.5,sign*12.8,lo),P(s+2.5,-sign*12.8,hi),1.5,1.8)
        # Architectural uplight fittings on the shaft's inner edge.
        for t in (-15.1,15.1):
            local_box(amber,s-.7,t,deck+1.0,.46,.26,.53)
            local_box(amber,s+.7,t,deck+1.0,.46,.26,.53)
    # Under-span marine navigation lights, south-fender beacons and tower
    # obstruction lights use their own physical fixtures.
    center=(tS+tN)/2
    for side in (-1,1):
        for j in range(3):
            local_box(nav_white,center,side*13.10,altitude(center)-2.3-j*.90,.45,.31,.44)
        local_box(nav_green,center,side*13.10,altitude(center)-5.1,.45,.31,.44)
        for ds in (-18,18):
            local_box(red,tS+ds,side*37,3.3,.43,.33,.43)
    # Main cable sag and side spans fit the verified tower and anchorage
    # positions. Sag near midspan is inferred from the elevated photographs.
    def cable(s):
        if s<tS:
            f=(s-southCable)/(tS-southCable)
            a=altitude(southCable)+4.0
            return a+(towerY-1.2-a)*f*f
        if s<=tN:
            u=2*(s-tS)/(tN-tS)-1
            return 90.0+(towerY-1.2-90.0)*u*u
        f=(northCable-s)/(northCable-tN);a=altitude(northCable)+4.0
        return a+(towerY-1.2-a)*f*f
    cable_ss=np.linspace(southCable,northCable,math.ceil((northCable-southCable)/7)+1)
    for t in (-13.9,13.9):
        for a,b in zip(cable_ss,cable_ss[1:]):
            steel_light.add_tube(P(a,t,cable(a)),P(b,t,cable(b)),.46,10)
        for s in np.arange(southCable+15.24,northCable,15.24):
            if min(abs(s-tS),abs(s-tN))<7.0:continue
            hi=cable(s);lo=altitude(s)-.1
            if hi>lo:
                for ss in (s-.22,s+.22):
                    steel_dark.add_tube(P(ss,t,lo),P(ss,t,hi),.034,6)
                local_box(steel,s,t,hi,.98,.54,.49)
                # Connector plate and the two exposed clamp nuts visible in
                # the close-up of paired suspender ropes.
                local_box(steel_light,s,t,lo+.45,.32,.28,.76)
                for ss in (s-.20,s+.20):
                    q0=P(ss,t+.21,lo+.45)
                    rivet(q0,pt(basis(ss)[0][0],0,basis(ss)[0][1]),.082)
    # The side-span cables continue over their concrete pylons down into
    # the mapped cable anchorages instead of stopping above the roadway.
    for endpoint,uid in ((southCable,'way/1560010167'),(northCable,'way/1560010149')):
        anchor=record['parts'][uid];anchor_s=s_at(anchor['lat'])
        ss=np.linspace(endpoint,anchor_s,16)
        y0=cable(endpoint);y1=altitude(anchor_s)-11.0
        for side in (-13.9,13.9):
            for i,(a,b) in enumerate(zip(ss,ss[1:])):
                fa=i/(len(ss)-1);fb=(i+1)/(len(ss)-1)
                steel_light.add_tube(P(a,side,y0+(y1-y0)*fa),P(b,side,y0+(y1-y0)*fb),.46,9)
    # South and north anchorage structures, two pairs of concrete pylons,
    # and the open steel arch over historic Fort Point.
    for uid,part in record['parts'].items():
        if 'Tower' in part['name']:continue
        x,z=M.to_xz(part['lon'],part['lat']);s=s_at(part['lat'])
        v,d=basis(s);q=np.array([x-ax,z-az]);along=pos(s);side=float(np.dot(q-along,v))
        poly=np.array([M.to_xz(*p) for p in part['coordinates'][0][:-1]])
        poly-=np.array([ax,az]);r=np.column_stack((poly,np.zeros(len(poly))))
        y=altitude(s)
        if 'Pylon' in part['name']:
            # Pier geometry follows survey footprint; the rearward piers are
            # embedded below the local cliff/embankment rather than floating.
            local_box(concrete,s,side,(y+4)/2,6.0,max(4,y-4),9.5)
            local_box(concrete,s,side,y+1.5,6.7,3.0,10.2)
        else:
            # Massive cable anchorage is a low concrete block covered by the
            # highway; the actual plan is retained and roof stays under deck.
            if np.sum(r[:,0]*np.roll(r[:,1],-1)-r[:,1]*np.roll(r[:,0],-1))>0:r=r[::-1]
            ring_band(concrete,[r],max(3,y-29),y-7.7)
            roof_cap(concrete,[r],y-7.7)
            for a,b in zip(r,np.roll(r,-1,axis=0)):
                c,u,n,L=edge(a,b)
                if L>3:
                    face_box(concrete,c,u,n,L/2,y-8.2,L,.86,.65,.29)
                    for xx in np.arange(2.5,L-1,6.7):
                        face_box(concrete,c,u,n,xx,y-17.3,.42,16.2,.55,.25)
    arch_a=s_at(37.80995);arch_b=s_at(37.810958)
    arch_ss=np.linspace(arch_a,arch_b,24)
    for t in (-12.0,12.0):
        def arch_y(s):
            u=2*(s-arch_a)/(arch_b-arch_a)-1
            return 16+40*(1-u*u)
        for a,b in zip(arch_ss,arch_ss[1:]):
            ya,yb=arch_y(a),arch_y(b)
            member(steel,P(a,t,ya),P(b,t,yb),.55)
            member(steel_dark,P(a,t,ya-3.2),P(b,t,yb-3.2),.43)
            member(steel,P(a,t,ya),P(a,t,altitude(a)-7.4),.29)
            member(steel,P(a,t,ya-3.2),P(b,t,yb),.20)
        for a in arch_ss[::3]:
            member(steel_dark,P(a,-12.0,arch_y(a)-1.1),P(a,12.0,arch_y(a)-1.1),.40)
    # End approach piers sit below the roadway; the model covers the whole
    # engineering asset while the landscape stays in the city terrain layers.
    for s in np.arange(northCable+50,length-22,65):
        local_box(concrete,s,0,altitude(s)-15.0,11.0,15.8,7.0)
        local_box(concrete,s,0,altitude(s)-8.0,22.0,2.0,6.0)
    return [steel,steel_dark,steel_light,concrete,asphalt,path,amber,red,ivory,net,nav_green,nav_white,rail_infill]


def compact_bridge_glb(path):
    """Drop unused UV data from solid paint and narrow indices where legal.

    The resulting GLB keeps the complete geometry, normals and textured road/
    concrete/net surfaces. It also retains external shared texture URIs.
    """
    raw=path.read_bytes()
    json_length=struct.unpack_from('<I',raw,12)[0]
    gltf=json.loads(raw[20:20+json_length])
    binary=raw[20+json_length+8:]
    prims=[p for m in gltf['meshes'] for p in m['primitives']]
    for p in prims:
        m=gltf['materials'][p['material']]
        has_texture=any(k.endswith('Texture') for k in m) or any(k.endswith('Texture') for k in m['pbrMetallicRoughness'])
        if not has_texture:p['attributes'].pop('TEXCOORD_0',None)
    old_accessors=gltf['accessors']
    old_views=gltf['bufferViews']
    used=sorted({i for p in prims for i in [p['indices'],*p['attributes'].values()]})
    mapping={old:new for new,old in enumerate(used)}
    accessors=[dict(old_accessors[u]) for u in used]
    for p in prims:
        p['indices']=mapping[p['indices']]
        p['attributes']={k:mapping[v] for k,v in p['attributes'].items()}
    index_ids={p['indices'] for p in prims}
    views=[];chunks=[];offset=0
    def append(v,data):
        nonlocal offset
        bv=dict(v,byteOffset=offset,byteLength=len(data))
        views.append(bv)
        aligned=data+b'\x00'*((-len(data))%4)
        chunks.append(aligned);offset+=len(aligned)
        return len(views)-1
    for i,a in enumerate(accessors):
        v=old_views[a['bufferView']]
        start=v.get('byteOffset',0)
        data=binary[start:start+v['byteLength']]
        if i in index_ids and a['componentType']==5125:
            index=np.frombuffer(data,dtype='<u4',count=a['count'])
            if index.max()<65536:
                data=index.astype('<u2').tobytes();a['componentType']=5123
        a['bufferView']=append(v,data)
    for img in gltf.get('images',[]):
        if 'bufferView' in img:
            v=old_views[img['bufferView']];start=v.get('byteOffset',0)
            img['bufferView']=append(v,binary[start:start+v['byteLength']])
    gltf['accessors']=accessors;gltf['bufferViews']=views
    blob=b''.join(chunks);gltf['buffers'][0]['byteLength']=len(blob)
    js=json.dumps(gltf,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    js+=b' '*((-len(js))%4)
    output=struct.pack('<III',0x46546c67,2,12+8+len(js)+8+len(blob))
    output+=struct.pack('<II',len(js),0x4e4f534a)+js
    output+=struct.pack('<II',len(blob),0x004e4942)+blob
    path.write_bytes(output)
    return len(output)


GENERATORS={
 'fort-point':fort_point,
 'round-house-cafe':roundhouse,
 'golden-gate-welcome-center':welcome,
 'bridge-cafe':bridge_cafe,
 'golden-gate-administration':administration,
 'warming-hut':warming,
}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--only',choices=[*GENERATORS,'golden-gate-bridge'])
    args=parser.parse_args()
    if args.prepare:prepare_geometry()
    data=load(REF)
    for name,fn in GENERATORS.items():
        if args.only and args.only!=name:continue
        stats=write_glb(REGION/'landmarks'/f'{name}.glb',fn(data['buildings'][name]),scene_name=name)
        print(name,json.dumps(stats),flush=True)
    if not args.only or args.only=='golden-gate-bridge':
        path=REGION/'landmarks/golden-gate-bridge.glb'
        stats=write_glb(path,bridge_mesh(data['bridge']),scene_name='golden-gate-bridge')
        stats['bytes']=compact_bridge_glb(path)
        print('golden-gate-bridge',json.dumps(stats),flush=True)


if __name__=='__main__':
    main()
