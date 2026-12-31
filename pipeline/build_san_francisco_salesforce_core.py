#!/usr/bin/env python3
"""Reproducible geometry for the three core Transbay landmarks.

Footprints and park ways are extracted from the pinned OSM snapshot. Heights,
taper and crown profiles use the architectural photographs, design dimensions
and USGS 3DEP lidar cross sections documented in the corresponding dossiers.
"""
import json
import math
from pathlib import Path
import numpy as np
import osmium
import shapely as sh
from shapely.geometry import Polygon, LineString, Point
from shapely import affinity
from build_region import LocalENU, RasterGrid
from build_san_francisco_ferry_landmarks import local_geom, polys, edges, roof, solid, xyz, wall, band
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

REGION=REPO_ROOT/'north-america/united-states/california/san-francisco/salesforce-transbay'
RAW=REPO_ROOT/'raw-sources/san-francisco/planning'
TOWER_IDS={431972186:'salesforce-tower',445566153:'181-fremont',542375290:'salesforce-transit-center'}


def read_main():
    records={}
    for line in (RAW/'osm-footprints.jsonl').open():
        record=json.loads(line)
        key=record['id'].split('/')[-1]
        if key.isdigit() and int(key) in TOWER_IDS:
            enu=LocalENU(record['x'],record['y'])
            shape=sh.from_wkb(bytes.fromhex(record['wkb']))
            records[int(key)]=(enu,shape,local_geom(shape,enu,.10))
    return records


def materials():
    return {
        'glass':MeshBuilder('mat_glass_clear_structural',base_color=(.28,.43,.57,1),emissive=(.045,.060,.080)),
        'glassPale':MeshBuilder('mat_glass_clear_structural',base_color=(.52,.67,.76,1),emissive=(.07,.09,.11)),
        'silver':MeshBuilder('mat_metal_anodized_silver',base_color=(.84,.87,.9,1)),
        'dark':MeshBuilder('mat_metal_anodized_silver',base_color=(.29,.34,.39,1)),
        'concrete':MeshBuilder('mat_concrete_architectural',base_color=(.72,.74,.74,1)),
        'crown':MeshBuilder('mat_metal_anodized_silver',base_color=(.64,.68,.72,1),emissive=(.15,.16,.17)),
        'led':MeshBuilder('mat_led_accent_secondary',base_color=(1.,.93,.76,1),emissive=(1.,.87,.64)),
        'ledWhite':MeshBuilder('architectural_luminaire',base_color=(.84,.92,1.,1),emissive=(.80,.88,1.)),
        'red':MeshBuilder('aviation_obstruction_luminaire',base_color=(1.,.15,.08,1),emissive=(1.,.035,.01)),
        'grass':MeshBuilder('park_lawn',base_color=(.13,.30,.075,1),roughness=.96),
        'garden':MeshBuilder('garden_planting',base_color=(.12,.23,.075,1),roughness=.96),
        'leaf':MeshBuilder('mat_foliage_canopy_lush',base_color=(.42,.65,.28,1)),
        'leafDeep':MeshBuilder('mat_foliage_canopy_lush',base_color=(.29,.48,.19,1)),
        'leafPale':MeshBuilder('mat_foliage_canopy_lush',base_color=(.65,.76,.32,1)),
        'skyGlass':MeshBuilder('mat_glass_clear_structural',base_color=(.68,.84,.90,1),emissive=(.02,.025,.03)),

        'trunk':MeshBuilder('tree_bark',base_color=(.30,.23,.13,1),roughness=.92),
        'paving':MeshBuilder('mat_stone_granite_plaza',base_color=(.86,.87,.83,1)),
        'screen':MeshBuilder('mat_metal_anodized_silver',base_color=(.94,.95,.93,1),double_sided=True),
    }


def ring(shape,count):
    p=max(polys(sh.orient_polygons(shape,exterior_cw=True)),key=lambda a:a.area)
    line=p.exterior
    return np.array([line.interpolate(line.length*i/count).coords[0] for i in range(count)])


def loft(mesh,lower,upper,y0,y1):
    for i in range(len(lower)):
        j=(i+1)%len(lower)
        mesh.add_quad(xyz(lower[i],y0),xyz(lower[j],y0),xyz(upper[j],y1),xyz(upper[i],y1))


def beam(mesh,p,q,width,depth=None):
    p=np.asarray(p,dtype=float);q=np.asarray(q,dtype=float)
    axis=q-p;n=np.linalg.norm(axis)
    if n<.01:return
    axis/=n
    side=np.cross(axis,[0,1,0])
    if np.linalg.norm(side)<.02:side=np.cross(axis,[0,0,1])
    side/=np.linalg.norm(side)
    other=np.cross(axis,side)
    w=side*width*.5;d=other*(depth or width)*.5
    a=[p-w-d,p+w-d,p+w+d,p-w+d];b=[q-w-d,q+w-d,q+w+d,q-w+d]
    for k in range(4):
        j=(k+1)%4
        mesh.add_quad(a[k],a[j],b[j],b[k])
    mesh.add_quad(*a[::-1]);mesh.add_quad(*b)


def panel(mesh,a,b,c,d):
    mesh.add_quad(a,b,c,d)


def taper_salesforce(y):
    # 3DEP exterior returns binned at 10 m and architect's 1070 ft top.
    # The lower shaft swells subtly; upper occupied floors and crown taper faster.
    return np.interp(y,[0,7,30,80,150,180,200,230,250,270,280,290,300,310,320,326],
                        [.98,.97,.98,.988,1.,.985,.96,.93,.89,.84,.78,.73,.68,.59,.53,.43])


def salesforce(shape):
    m=materials();r=ring(shape,64)
    # Recessed transparent lobby beneath the first continuous sunshade.
    solid(m['concrete'],m['concrete'],shape.buffer(-.38),-2.8,0.)
    loft(m['glassPale'],r*.94,r*.97,0,8.4)
    heights=np.linspace(8.4,280.4,59)
    for k,(y0,y1) in enumerate(zip(heights[:-1],heights[1:])):
        a=r*taper_salesforce(y0);b=r*taper_salesforce(y1)
        loft(m['glass'],a*.974,b*.974,y0,y1)
        # Deep projecting continuous horizontal blades catch the daylight.
        loft(m['silver'],a*.974,a*1.002,y0,y0+.15)
        loft(m['silver'],a*1.002,a*1.002,y0+.15,y0+.39)
        loft(m['silver'],a*1.002,a*.974,y0+.39,y0+.48)
        for i in range(0,len(a),1):
            j=(i+1)%len(a);u=a[i]*.983;v=b[i]*.983
            delta=a[j]-a[i];length=np.linalg.norm(delta)
            if length<.25:continue
            t=delta/length*.065
            m['silver'].add_quad(xyz(u-t,y0+.45),xyz(u+t,y0+.45),xyz(v+t,y1-.04),xyz(v-t,y1-.04))
            # Occupancy glow as a restrained subset of authentic individual bays.
            if (i*17+k*13)%47==11:
                p=(a[i]*.72+a[j]*.28)*.979;q=(a[i]*.30+a[j]*.70)*.979
                wall(m['led'],p,q,y0+.88,y0+1.08)
    # 150-foot perforated aluminum crown with vertical ribs and low-key LED rows.
    for y0,y1 in zip(np.linspace(280.4,326,16)[:-1],np.linspace(280.4,326,16)[1:]):
        a=r*taper_salesforce(y0);b=r*taper_salesforce(y1)
        loft(m['crown'],a*.985,b*.985,y0,y1)
        loft(m['silver'],a*.985,a,y0,y0+.15)
        for i in range(len(a)):
            j=(i+1)%len(a)
            p=a[i];q=b[i]
            t=(a[j]-a[i])/np.linalg.norm(a[j]-a[i])*.09
            m['silver'].add_quad(xyz(p-t,y0+.08),xyz(p+t,y0+.08),xyz(q+t,y1),xyz(q-t,y1))
            if i%2==0:
                u=(a[i]*.62+a[j]*.38)*1.001;v=(a[i]*.36+a[j]*.64)*1.001
                wall(m['ledWhite'],u,v,y0+.6,y0+.84)
    top=r*taper_salesforce(326)
    # The 2022 overhead photo exposes the interior plant deck behind the crown.
    inner=top*.88
    loft(m['dark'],inner[::-1],inner[::-1],321.0,326)
    roof(m['dark'],Polygon(inner),321.0)
    roof(m['silver'],Polygon(top).difference(Polygon(inner)),326.0)
    for sign in (-1,1):
        m['concrete'].add_box(sign*4.6,322.65,0,5.1,3.3,12.4,yaw=.66)
        for k in range(4):
            m['dark'].add_box(sign*4.6,324.6,(k-1.5)*2.8,2.3,.55,1.7,yaw=.66)
    m['silver'].add_box(0,323.0,0,2.2,4.,10.2,yaw=.66)
    # Tall exposed mullions in the lobby and warm ground entrance.
    for i in range(0,len(r),2):
        a=r[i]*.947
        beam(m['silver'],xyz(a,0),xyz(a,8.4),.21,.28)
    return m


def projected_roof_ring(shape):
    # Principal faces of the mapped footprint, retaining the genuine notch.
    r=np.array(max(polys(shape.simplify(.72)),key=lambda a:a.area).exterior.coords[:-1])
    if Polygon(r).exterior.is_ccw:r=r[::-1]
    return r


def fremont_profile(r,y):
    # Measured asymmetric shrink in 3DEP sections; north face recedes most.
    out=r.copy()
    scale=np.interp(y,[0,24,80,130,170,215,230],[.87,.87,.87,.84,.82,.80,.79])
    out*=scale
    out[:,0]-=np.interp(y,[0,70,140,220],[.7,.7,1.9,1.7])
    out[:,1]+=np.interp(y,[0,70,140,220],[0,.8,3.5,5.6])
    return out


def fremont(shape):
    m=materials();r=projected_roof_ring(shape)
    solid(m['concrete'],m['concrete'],shape,-2.8,0.)
    lower=np.linspace(0,155,38);upper=np.linspace(155,214,19);heights=np.r_[lower,upper[1:]]
    for k,(y0,y1) in enumerate(zip(heights[:-1],heights[1:])):
        a=fremont_profile(r,y0);b=fremont_profile(r,y1)
        for i,p in enumerate(a):
            j=(i+1)%len(a);q=a[j];s=b[i];t=b[j]
            count=max(1,round(np.linalg.norm(q-p)/1.75))
            for k2 in range(count):
                u=k2/count;v=(k2+1)/count
                q0=p+(q-p)*u;q1=p+(q-p)*v;t0=s+(t-s)*u;t1=s+(t-s)*v
                panel(m['glass'],xyz(q0,y0),xyz(q1,y0),xyz(t1,y1),xyz(t0,y1))
                wall(m['dark'],q0,q1,y0,y0+.22,.035)
                half=(q1-q0)/np.linalg.norm(q1-q0)*.038
                panel(m['silver'],xyz(q0-half,y0+.22),xyz(q0+half,y0+.22),xyz(t0+half,y1),xyz(t0-half,y1))
                if (k*5+k2*13+i*7)%29==5:
                    wall(m['led'],q0+(q1-q0)*.18,q1-(q1-q0)*.12,y0+.4,y0+.6,.05)
    # Roof planes are oblique, rising at the west apex which carries the mast.
    base=fremont_profile(r,214)
    west=int(np.argmin(base[:,0]))
    # Photos show opposing rising triangular frames. Fit corner elevations to
    # the actual mast at the western projection and lower east roof returns.
    high=np.array([220+8*np.clip((-x)/22,0,1)+3*np.clip(z/22,0,1) for x,z in base])
    high[west]=229.
    for i,p in enumerate(base):
        j=(i+1)%len(base);q=base[j]
        panel(m['glassPale'],xyz(p,214),xyz(q,214),xyz(q,high[j]),xyz(p,high[i]))
        # Glazed lantern has vertical metallic divisions and white inner lights.
        count=max(2,round(np.linalg.norm(q-p)/1.7))
        for k in range(count):
            u=k/count;c=p+(q-p)*u;h=high[i]+(high[j]-high[i])*u
            beam(m['silver'],xyz(c,214),xyz(c,h),.14,.17)
            if k%2==0:
                q0=c+(q-p)*.14/count;q1=c+(q-p)*.55/count
                wall(m['ledWhite'],q0,q1,214.4,h-.8,.055)
    cap=np.mean(base,axis=0)
    for i,p in enumerate(base):
        j=(i+1)%len(base)
        m['dark'].add_mesh(np.array([xyz(cap,218.6),xyz(base[j],high[j]),xyz(p,high[i])]),np.array([0,1,2]))
        beam(m['silver'],xyz(p,high[i]),xyz(base[j],high[j]),1.02,.74)
    # Broad exterior braced frames, diagonal megabraces and belt-truss zone.
    corners=sorted(set([int(np.argmin(r[:,0])),int(np.argmax(r[:,0])),int(np.argmin(r[:,1])),int(np.argmax(r[:,1]))]))
    corners=sorted(corners)
    for i,j in zip(corners,corners[1:]+corners[:1]):
        def corner(index,height):return xyz(fremont_profile(r,height)[index]*1.012,height)
        for h0,h1 in [(0,154),(159,214)]:
            beam(m['silver'],corner(i,h0),corner(i,h1),1.60,.95)
        beam(m['silver'],corner(i,0),corner(j,152),1.86,.96)
        beam(m['silver'],corner(j,159),corner(i,214),1.72,.95)
        center=(np.asarray(corner(i,155))+np.asarray(corner(j,155)))*.5
        center[1]=151.8
        beam(m['silver'],corner(i,160),center,1.05,.74)
        beam(m['silver'],center,corner(j,160),1.05,.74)
        beam(m['silver'],corner(i,151.5),corner(j,151.5),1.0,.63)
        beam(m['silver'],corner(i,160.5),corner(j,160.5),1.0,.63)
    p=base[west]
    m['silver'].add_cylinder(p[0],228.0,p[1],.65,.08,18.9,segments=8)
    m['red'].add_sphere(p[0],246.68,p[1],.20,sectors=8,rings=4)
    return m


def park_sources(geo):
    # All relevant ways are extracted reproducibly; only level=3 and actual road
    # passages are used, no fabricated map geometries.
    near=geo.buffer(.00012);out=[]
    f=osmium.FileProcessor(RAW/'SanFrancisco.osm.pbf').with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    for a in f:
        t=dict(a.tags)
        if not (t.get('level')=='3' or (t.get('tunnel')=='building_passage' and t.get('name')) or (t.get('building:part') and t.get('roof:shape')=='dome')):
            continue
        coords=[(n.lon,n.lat) for n in a.nodes if n.location.valid()]
        if len(coords)<2 or not near.intersects(LineString(coords)):continue
        out.append((a.id,t,coords))
    return out


def map_line(coords,enu):
    return LineString([((x-enu.lon0)*enu.m_per_lon,-(y-enu.lat0)*enu.m_per_lat) for x,y in coords])


def canopy(mesh,mullion,shape,y,h):
    # The mapped oculus plan is an oriented ellipse; glass panels and both
    # radial and concentric metal mullions are genuinely three dimensional.
    p=np.array(shape.centroid.coords[0])
    rect=np.asarray(shape.minimum_rotated_rectangle.exterior.coords)[:4]
    side=rect[1]-rect[0];other=rect[2]-rect[1]
    rx=np.linalg.norm(side)*.47;rz=np.linalg.norm(other)*.47
    tangent=side/np.linalg.norm(side);normal=other/np.linalg.norm(other)
    ang=np.arange(24)*2*math.pi/24
    prev=None;prevy=y
    for k in range(7):
        theta=k/6*math.pi*.5
        scale=max(.012,math.cos(theta));yy=y+math.sin(theta)*h
        r=p+rx*scale*np.cos(-ang)[:,None]*tangent+rz*scale*np.sin(-ang)[:,None]*normal
        if Polygon(r).exterior.is_ccw:r=r[::-1]
        if prev is not None:
            loft(mesh,prev,r,prevy,yy)
            for i in range(0,len(r),2):
                beam(mullion,xyz(prev[i],prevy),xyz(r[i],yy),.075,.075)
        if k<6:
            for i in range(len(r)):
                band(mullion,r[i],r[(i+1)%len(r)],yy,.075,.075)
        prev=r;prevy=yy
    roof(mesh,Polygon(prev),y+h)


def transit(enu,geo,shape):
    m=materials();level=21.336
    ways=park_sources(geo)
    path=[]
    lawns=[];plazas=[];oculi=[];crossings=[];bridge_lines=[];bridges=[]
    for id,t,coords in ways:
        l=map_line(coords,enu)
        if t.get('tunnel')=='building_passage' and t.get('name') in ['1st Street','Fremont Street','Beale Street']:
            crossings.append(l.buffer(13.2,cap_style='flat'))
            bridge_lines.append(l)
        if t.get('building:part') and t.get('roof:shape')=='dome' and l.is_ring:
            oculi.append(Polygon(l.coords))
        if t.get('level')!='3':continue
        if t.get('highway') in ('footway','pedestrian') and t.get('indoor') is None:
            if t.get('bridge')=='yes':bridges.append(l)
            if t.get('area')=='yes' and l.is_ring and Polygon(l.coords).is_valid:
                plazas.append((Polygon(l.coords),t.get('surface')))
            else:path.append(l.buffer(1.8 if len(coords)>8 else 1.15,cap_style='round'))
        if (t.get('landuse')=='grass' or t.get('leisure') in ('playground','outdoor_seating')) and l.is_ring:
            p=Polygon(l.coords)
            if p.is_valid:lawns.append(p)
    deck=shape.buffer(-.75).simplify(.12)
    lower=shape.buffer(-5).simplify(.24)
    # Street-level retail volumes stay open at the mapped street crossings.
    passage=sh.union_all(crossings) if crossings else Polygon()
    lower=lower.difference(passage)
    for p in polys(lower):
        solid(m['concrete'],m['concrete'],p,-4.9,0)
        solid(m['glass'],m['concrete'],p.buffer(-.5),0,7.35)
        for a,b in edges(p):
            d=b-a;n=np.linalg.norm(d);count=max(1,round(n/4))
            for k in range(count):
                c=a+d*k/count
                beam(m['silver'],xyz(c,0),xyz(c,7.5),.16,.45)
    # Ground-level covered streets are omitted by the generic tunnel filter.
    # Restore their real geometry on the bare-earth ground surface.
    ground_path=RAW.parent/'salesforce-transbay/raster/ground.json'
    dtm=RasterGrid(json.loads(ground_path.read_text()))
    baseheight=dtm.sample(enu.lon0,enu.lat0)
    street=MeshBuilder('mat_asphalt_road_lanes',base_color=(.86,.86,.86,1))
    m['street']=street
    for line in bridge_lines:
        surface=line.buffer(7.2,cap_style='flat').intersection(shape)
        for p in polys(surface):
            for triangle in sh.constrained_delaunay_triangles(p).geoms:
                rtri=np.array(triangle.exterior.coords)[:3]
                u=rtri[1]-rtri[0];v=rtri[2]-rtri[0]
                if u[0]*v[1]-u[1]*v[0]>0:rtri=rtri[::-1]
                vertices=[]
                for x,z in rtri:
                    y=dtm.sample(enu.lon0+x/enu.m_per_lon,enu.lat0-z/enu.m_per_lat)-baseheight+.1
                    vertices.append((x,y,z))
                street.add_mesh(np.asarray(vertices),np.array([0,1,2]),uv=rtri/8)
    # Full second-level deck across the streets, with recessed dark bus facade.

    solid(m['concrete'],m['concrete'],shape.buffer(-2.0),7.3,8.5)
    solid(m['glass'],m['concrete'],shape.buffer(-3.4),8.5,level-.6)
    # Perforated screen: loft a sequence of hole-bearing modules through
    # the photographed outward-bulging section and the mapped wavy perimeter.
    r=ring(shape,256)
    center=np.mean(r,axis=0)
    # True normal offsets preserve the longitudinal wave and thin end caps.
    normals=[]
    for k in range(len(r)):
        tangent=r[(k+1)%len(r)]-r[(k-1)%len(r)]
        normals.append(np.array([-tangent[1],tangent[0]])/np.linalg.norm(tangent))
    normals=np.asarray(normals)
    heights=[8.25,10.45,12.7,14.95,17.20,19.45,21.85]
    offsets=[-3.1,-1.35,-.35,0,-.38,-1.12,-2.05]
    for row,(h0,h1) in enumerate(zip(heights[:-1],heights[1:])):
        a=r+normals*offsets[row];b=r+normals*offsets[row+1]
        for i in range(len(r)):
            j=(i+1)%len(r)
            p=[np.array(xyz(a[i],h0)),np.array(xyz(a[j],h0)),
               np.array(xyz(b[j],h1)),np.array(xyz(b[i],h1))]
            # Four irregular rhombus apertures per panel, preserving the
            # translucent filigree appearance using original physical holes.
            def bil(u,v):return (p[0]*(1-u)+p[1]*u)*(1-v)+(p[3]*(1-u)+p[2]*u)*v
            for col in range(2):
                for sub in range(2):
                    x0=col*.5;x1=x0+.5;y0=sub*.5;y1=y0+.5
                    c=(x0+x1)*.5;d=(y0+y1)*.5
                    w=.17 if (i+row+col)%3 else .20;h=.19
                    outer=[bil(x0,y0),bil(x1,y0),bil(x1,y1),bil(x0,y1)]
                    inner=[bil(c,d-h),bil(c+w,d),bil(c,d+h),bil(c-w,d)]
                    indices=[]
                    for k in range(4):
                        n=(k+1)%4
                        indices.extend([k,n,4+k,n,4+n,4+k])
                    m['screen'].add_mesh(np.asarray(outer+inner),np.array(indices))
            if row==0:
                wall(m['ledWhite'],a[i],a[j],h0-.12,h0-.035)
    # Slender V columns, on each side of the terminal as seen from street level.
    for k in range(0,len(r),5):
        p=r[k];n=normals[k]
        c=p-n*3.0
        if passage.buffer(.9).covers(Point(c)):continue
        t=np.array([n[1],-n[0]])
        for direction in (-1,1):
            beam(m['concrete'],xyz(c,0),xyz(c+t*2.8*direction+n*.8,8.45),.72,.72)
    solid(m['concrete'],m['paving'],deck,level-.55,level)
    # Rooftop landscape: the mapped perimeter loop and internal walking routes
    # are used directly. Other planted compartments are fitted to these paths.
    walk=sh.union_all(path).intersection(deck) if path else Polygon()
    lawn=sh.union_all(lawns).intersection(deck) if lawns else Polygon()
    paved=sh.union_all([g for g,s in plazas if s!='glass']).intersection(deck) if plazas else Polygon()
    if not walk.is_empty:roof(m['paving'],walk,level+.09)
    if not paved.is_empty:roof(m['paving'],paved,level+.12)
    if not lawn.is_empty:roof(m['grass'],lawn.difference(walk),level+.10)
    planting=deck.buffer(-2).difference(sh.union_all([walk.buffer(.28),paved,lawn]).buffer(.08))
    # Exclude oculus glass and mapped playgrounds from plant beds.
    glass_areas=[g for g,s in plazas if s=='glass']+oculi
    for g in glass_areas:
        if not g.is_valid:continue
        planting=planting.difference(g.buffer(1.5))
        if g.area>5:
            canopy(m['skyGlass'],m['silver'],g,level+.25,min(3.4,math.sqrt(g.area)*.19))
    for p in polys(planting):
        if p.area>4:roof(m['garden'],p,level+.075)
    # Mature trees in planted beds sampled deterministically, actual placements
    # approximate; lawn and path clearances come from the mapped park geometry.
    rng=np.random.default_rng(542375290)
    xmin,zmin,xmax,zmax=deck.bounds
    tree_points=[]
    plant_interior=planting.buffer(-1.5)
    for k in range(6500):
        if len(tree_points)>=310:break
        point=np.array([rng.uniform(xmin,xmax),rng.uniform(zmin,zmax)])
        if not plant_interior.covers(Point(point)):continue
        if tree_points and min(np.linalg.norm(point-other) for other in tree_points)<3.15:continue
        tree_points.append(point)
        x,z=point;h=rng.uniform(2.3,5.7);radius=rng.uniform(.95,2.15)
        m['trunk'].add_cylinder(x,level,z,.11,.068,h*.73,segments=5)
        leaf=m[['leaf','leafDeep','leafPale'][len(tree_points)%3]]
        leaf.add_sphere(x,level+h*.75,z,radius,ry=radius*1.15,sectors=7,rings=5)
    # Dense low layered landscaping in approximately observed planted groups;
    # deterministic placement respects the actual paths, plaza and skylights.
    for p in tree_points[::2]:
        for angle in (0,2.1,4.2):
            c=p+1.25*np.array([math.cos(angle),math.sin(angle)])
            if not planting.covers(Point(c)):continue
            m['leafDeep'].add_sphere(c[0],level+.43,c[1],.72,ry=.56,sectors=6,rings=4)
    for a,b in edges(deck):
        band(m['silver'],a,b,level+.68,.10,.13)
    # Pedestrian bridge mapped by OSM; elevated walkway joins adjacent lobby.
    for l in bridges:
        a,b=np.array(l.coords)[[0,-1]]
        if np.linalg.norm(b-a)>22:continue
        g=l.buffer(1.48,cap_style='flat')
        solid(m['silver'],m['paving'],g,level-.38,level+.08)
        for u,v in edges(g):
            band(m['silver'],u,v,level+1.02,.12,.10)
            if np.linalg.norm(v-u)>2:
                wall(m['glassPale'],u,v,level+.10,level+.92)
    return m


def main():
    REGION.joinpath('landmarks').mkdir(parents=True,exist_ok=True)
    records=read_main()
    for id,name in TOWER_IDS.items():
        enu,geo,shape=records[id]
        builders=salesforce(shape) if id==431972186 else fremont(shape) if id==445566153 else transit(enu,geo,shape)
        result=write_glb(REGION/'landmarks'/f'{name}.glb',list(builders.values()),name)
        print(name,result,flush=True)


if __name__=='__main__':
    main()
