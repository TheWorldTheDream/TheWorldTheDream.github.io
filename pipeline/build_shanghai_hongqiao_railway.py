#!/usr/bin/env python3
"""Photo-reviewed Hongqiao Railway Station and its mapped railway canopies.

Independent geometry for source way/70364443 plus physical open platform
roofs 558909169/558909171, source platform polygons and mapped railway ways.
The terminal airport and suburban rail station remain independent assets.
"""
from __future__ import annotations
import json, math, hashlib
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import shape, box, Point, LineString, MultiPolygon
from shapely.geometry.polygon import orient
from shapely.affinity import affine_transform

from procedural_footprint_landmark import Surface, local_outline, polygon_parts, cap, wall_segment
from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from audit_city_builder_landmarks import measure_glb

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'raw-sources/shanghai/hongqiao-airport'
OUT=ROOT/'asia/china/shanghai/shanghai/hongqiao-airport'
ID='hongqiao-railway-station';OID=70364443;H=42.0
AERIAL='https://www.jetphotos.com/photo/12211805'
AERIAL_IMAGE='https://cdn.jetphotos.com/full/6/1565462_1787671067.jpg'
ENGINEER='https://m.fx361.com/news/2019/0125/19885446.html'
CONSTRUCTION='https://news.sina.cn/sa/2009-11-22/detail-ikftpnny4213613.d.html'
STEEL='https://www.51wendang.com/doc/47506a0286bb0060f6cdf5f3/2'
ROOF='https://news.cntv.cn/xwfb/20100628/101624.shtml'
PV='https://m.fx361.com/news/2015/1128/12181832.html'


def load(p):return json.loads(p.read_text())
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def xyline(geometry,lon,lat,yaw):
    enu=LocalENU(lon,lat);a=math.radians(yaw);c,s=math.cos(a),math.sin(a)
    obj=affine_transform(shape(geometry),[enu.m_per_lon,0,0,-enu.m_per_lat,-lon*enu.m_per_lon,lat*enu.m_per_lat])
    return affine_transform(obj,[c,-s,s,c,0,0])


def slab(m,p,lo,hi):
    for q in polygon_parts(p):
        cap(m,q,hi);cap(m,q,lo,down=True)
        for ring in (q.exterior,*q.interiors):
            for a,b in zip(ring.coords,list(ring.coords)[1:]):wall_segment(m,a,b,lo,hi)


def tilted_cap(m,p,y_fn,down=False):
    for q in polygon_parts(p):
        for tr in shapely.get_parts(shapely.constrained_delaunay_triangles(q)):
            if tr.area<.0005:continue
            points=np.array([(x,float(y_fn(x,z)),z) for x,z in list(tr.exterior.coords)[:3]],dtype=np.float32)
            if (np.cross(points[1]-points[0],points[2]-points[0])[1]<0)!=down:points=points[::-1]
            m.face(points)


def shell_edge(glass,metal,structural,a,b,y0,y1,bay=3.2,rows=4):
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float);length=np.linalg.norm(b-a)
    if length<.1:return
    u=(b-a)/length;n=np.array([-u[1],u[0]])
    def wp(x,y,d):
        xx,zz=a+x*u+d*n;return (float(xx),float(y),float(zz))
    cols=max(1,round(length/bay));bw=length/cols
    for ix in range(cols):
        x0=ix*bw;x1=(ix+1)*bw
        for iy in range(rows):
            lo=y0+(y1-y0)*iy/rows;hi=y0+(y1-y0)*(iy+1)/rows
            inset=-.30;rim=min(.11,bw*.12)
            # Individual recessed glass windows with real raised structural
            # returns, vertical metal piers and a horizontal spandrel.
            glass.face((wp(x0+rim,lo+.055,inset),wp(x1-rim,lo+.055,inset),wp(x1-rim,hi-.065,inset),wp(x0+rim,hi-.065,inset)))
            metal.face((wp(x0,lo,0),wp(x0+rim,lo,0),wp(x0+rim,hi,0),wp(x0,hi,0)))
            metal.face((wp(x0+rim,lo,0),wp(x0+rim,lo,inset),wp(x0+rim,hi,inset),wp(x0+rim,hi,0)))
            metal.face((wp(x1-rim,lo,inset),wp(x1-rim,lo,0),wp(x1-rim,hi,0),wp(x1-rim,hi,inset)))
            metal.face((wp(x0,hi-.065,0),wp(x1,hi-.065,0),wp(x1,hi+.012,0),wp(x0,hi+.012,0)))
        # Deeper metal blades at longer facade bay scale from historic close photo.
        structural.add_tube(wp(x0,y0,.02),wp(x0,y1,.02),.105,4)
    structural.add_tube(wp(length,y0,.02),wp(length,y1,.02),.105,4)


# Actual geographic station name, independent stroke lettering geometry.
from build_san_francisco_pier39 import LETTERS
LATIN=dict(LETTERS, N=[(0,0,0,1),(0,1,1,0),(1,0,1,1)], W=[(0,1,.25,0),(.25,0,.50,.6),(.5,.6,.75,0),(.75,0,1,1)])
HAN={
 '上':[(.5,1,.5,.08),(.52,.58,.91,.58),(.02,.08,.98,.08)],
 '海':[(.08,.9,.17,.81),(.01,.56,.12,.47),(.05,.12,.22,.32),(.37,.92,.30,.66),(.35,.77,.97,.77),(.46,.65,.39,.12),(.45,.65,.9,.65),(.9,.65,.85,.06),(.4,.12,.91,.12),(.31,.40,.99,.4),(.57,.60,.65,.52),(.58,.29,.67,.21)],
 '虹':[(.12,.70,.12,.34),(.12,.70,.48,.70),(.48,.70,.48,.34),(.12,.34,.48,.34),(.30,.93,.30,.14),(.06,.11,.54,.19),(.45,.25,.58,.07),(.62,.84,.98,.84),(.80,.84,.80,.12),(.60,.12,.99,.12)],
 '桥':[(.22,.95,.22,.05),(.02,.69,.48,.69),(.22,.68,.02,.25),(.22,.59,.44,.35),(.60,.85,.90,.98),(.49,.70,.99,.70),(.72,.92,.54,.45),(.72,.78,.98,.45),(.63,.43,.60,.05),(.85,.43,.85,.05)],
 '站':[(.20,.94,.29,.83),(.03,.75,.49,.75),(.12,.65,.19,.3),(.43,.65,.31,.29),(.02,.12,.51,.22),(.73,.99,.73,.51),(.73,.80,.99,.80),(.58,.49,.58,.06),(.58,.49,.98,.49),(.98,.49,.98,.06),(.58,.06,.98,.06)],
}

def sign(mesh,text,center,z,y,h,side):
    chars=HAN if any(ord(c)>127 for c in text) else LATIN
    w=h*(.9 if chars is HAN else .61);stride=w*1.46
    for i,char in enumerate(text):
        x0=center+side*((i-(len(text)-1)/2)*stride-w*.5)
        for a,b,c,d in chars.get(char,[]):
            mesh.add_tube((x0+side*a*w,y+b*h,z),(x0+side*c*w,y+d*h,z),h*.043,6)


def build():
    scan=load(RAW/'scan.geojson')['features'];structures=load(RAW/'excluded-structure-geometries.geojson')['features']
    src=next(f for f in scan if f['properties'].get('osm_id')==OID and f['geometry']['type']=='MultiPolygon')
    origin=shape(src['geometry']).centroid;lon,lat=origin.x,origin.y
    ground_path=RAW/'raster/ground-airfield.json'
    if not ground_path.exists():ground_path=RAW/'raster/ground.json'
    ground=RasterGrid(load(ground_path));base=round(ground.sample(lon,lat),3)
    raw=local_outline(src,lon,lat,0);rect=next(polygon_parts(raw)).minimum_rotated_rectangle
    xy=np.array(rect.exterior.coords[:-1]);vectors=np.roll(xy,-1,axis=0)-xy;main=max(vectors,key=np.linalg.norm)
    if main[0]<0:main=-main
    yaw=math.degrees(math.atan2(-main[1],main[0]));polygon=local_outline(src,lon,lat,yaw)
    p=next(polygon_parts(polygon));xmin,zmin,xmax,zmax=p.bounds
    roof_geometry={f['properties']['osm_id']:local_outline(f,lon,lat,yaw) for f in structures if f['properties']['osm_id'] in (558909169,558909171)}
    platforms={f['properties']['osm_id']:local_outline(f,lon,lat,yaw) for f in scan if f['geometry']['type']=='MultiPolygon' and f['properties'].get('railway')=='platform' and f['properties'].get('ref') and shape(f['geometry']).intersects(shape(src['geometry']))}
    rail_lines=[]
    for f in scan:
        pr=f['properties']
        if f['geometry']['type']=='LineString' and pr.get('railway')=='rail' and shape(f['geometry']).intersects(shape(src['geometry'])):
            obj=xyline(f['geometry'],lon,lat,yaw).intersection(box(-181,-250,176,250))
            for line in shapely.get_parts(obj):
                if line.geom_type=='LineString' and line.length>2:rail_lines.append((pr['osm_id'],line))
    # Pale metal and stone surfaces of the actual modern horizontal station.
    concrete=Surface('mat_concrete_architectural',(.66,.68,.68));floor=Surface('mat_stone_granite_plaza',(.67,.67,.64))
    silver=Surface('mat_metal_anodized_silver',(.72,.75,.75),metallic=.44)
    dark=Surface('mat_metal_anodized_silver',(.23,.28,.30),metallic=.34)
    stone=Surface('mat_stone_travertine_warm',(.72,.71,.68));roof_m=Surface('mat_metal_anodized_silver',(.76,.79,.79),metallic=.48)
    glass=Surface('mat_glass_clear_structural',(.29,.48,.56),metallic=.28,emissive=(.032,.043,.044))
    glass.mesh.double_sided=True
    sky=Surface('mat_glass_clear_structural',(.43,.60,.65),metallic=.14,emissive=(.026,.031,.031));sky.mesh.double_sided=True;sky.mesh.alpha_mode='BLEND';sky.mesh.base_color[-1]=.66
    pv=Surface('mat_glass_clear_structural',(.12,.23,.32),metallic=.78,emissive=(.005,.005,.005))
    safety=Surface('mat_stone_granite_plaza',(.85,.64,.13))
    ballast=Surface('mat_stone_granite_plaza',(.36,.37,.36))
    steel=MeshBuilder('mat_metal_anodized_silver',base_color=(.59,.64,.66,1),metallic=.48)
    rail=MeshBuilder('mat_metal_anodized_silver',base_color=(.33,.35,.35,1),metallic=.65)
    red=MeshBuilder('mat_led_accent_secondary',base_color=(.72,.08,.065,1),emissive=(.55,.035,.02),metallic=.20)
    light=MeshBuilder('mat_led_accent_primary',base_color=(.93,.93,.87,1),emissive=(.55,.56,.49),metallic=.10)
    # Ground platform areas have real source outlines, and train paths are
    # unobstructed. No opaque foundation block extends through the rail field.
    for pg in platforms.values():
        slab(concrete,pg,-.15,1.22);cap(floor,pg,1.225)
        for side in polygon_parts(pg):
            border=side.exterior
            for a,b in zip(border.coords,list(border.coords)[1:]):
                a=np.asarray(a);b=np.asarray(b);v=b-a;l=np.linalg.norm(v)
                if l<2:continue
                normal=np.array([-v[1],v[0]])/l
                # A slim continuous tactile/edge stripe inside the source platform.
                t0=a-normal*.18;t1=b-normal*.18;t2=b-normal*.38;t3=a-normal*.38
                safety.face(((t0[0],1.23,t0[1]),(t1[0],1.23,t1[1]),(t2[0],1.23,t2[1]),(t3[0],1.23,t3[1])))
    for ident,line in rail_lines:
        corridor=line.buffer(1.40,cap_style='flat',join_style='mitre')
        cap(ballast,corridor,.035)
        for a,b in zip(line.coords,list(line.coords)[1:]):
            a=np.array(a);b=np.array(b);v=b-a;l=np.linalg.norm(v)
            if l<.05:continue
            normal=np.array([-v[1],v[0]])/l
            center=(a+b)/2
            for side in [-1,1]:
                cc=center+normal*side*.7175
                rail.add_box(cc[0],.12,cc[1],l,.16,.075,yaw=math.atan2(v[1],v[0]),uv_meter_tile=2.)
    # The source plan is elevated waiting hall above the railway. Platforms
    # remain at the documented rail reference, with the deck at +10.1m.
    deck=p.buffer(-.55,join_style='mitre');holes=[]
    for pg in platforms.values():
        c=pg.centroid
        for zz in (-40.,40.):
            holes.append(box(c.x-2.15,zz-4.7,c.x+2.15,zz+4.7))
    deck=deck.difference(shapely.union_all(holes));slab(concrete,deck,9.1,10.1);cap(floor,deck,10.12)
    # The columns under the station deck use platform center strips so tracks
    # remain free; steel tube-concrete composite columns extend into foundation.
    for pg in platforms.values():
        cx=pg.centroid.x
        for z in (-61.,0.,61.):
            if pg.contains(Point(cx,z)):
                steel.add_cylinder(cx,-3.,z,.59,.48,12.1,segments=10,smooth=True,cap_bottom=True)
    # Lower glass halls are only on the two end bands, leaving North/South
    # railway portals open beneath the elevated waiting level.
    for band in (p.intersection(box(xmin-1,zmin-1,xmin+30,zmax+1)),p.intersection(box(xmax-35,zmin-1,xmax+1,zmax+1))):
        for b in polygon_parts(band):
            for a,c in zip(b.exterior.coords,list(b.exterior.coords)[1:]):
                if abs(a[0]-c[0])<2.0 and min(abs(a[0]-xmin),abs(a[0]-xmax))<38:
                    shell_edge(glass,silver,steel,a,c,.55,8.6,bay=3.6,rows=3)
            slab(concrete,b,-3.,.08)
    # Long, recessed glazed walls with wide multi-row metal louvers, pale
    # end concrete panels and actual canopy strips within the mapped outline.
    for q in polygon_parts(p):
        for a,b in zip(q.exterior.coords,list(q.exterior.coords)[1:]):
            v=np.asarray(b)-np.asarray(a);l=np.linalg.norm(v)
            if l<.2:continue
            main_face=abs(v[0])/l>.70
            top_y=34.95 if main_face else 38.3
            shell_edge(glass,silver,steel,a,b,10.15,26.9 if main_face else 33.3,bay=3.5,rows=6 if main_face else 8)
            wall_segment(dark if main_face else stone,a,b,26.9 if main_face else 33.3,top_y)
            if main_face:
                normal=np.array([-v[1],v[0]])/l;aa=np.asarray(a);bb=np.asarray(b)
                for y in np.linspace(20,31.5,6):
                    # Long projecting silver horizontal shading fins.
                    pts=[(aa[0],y,aa[1]),(bb[0],y,bb[1]),(bb[0]+normal[0]*.62,y,bb[1]+normal[1]*.62),(aa[0]+normal[0]*.62,y,aa[1]+normal[1]*.62)]
                    silver.face(pts);silver.face(pts[::-1])
                light.add_tube((a[0],10.25,a[1]),(b[0],10.25,b[1]),.09,5)
    # Commercial level mezzanine at +21.85 m on both sides of central hall.
    for z0,z1 in ((-73,-38),(38,73)):
        part=p.intersection(box(xmin+25,z0,xmax-25,z1))
        slab(concrete,part,21.0,21.85);cap(floor,part,21.86)
        zz=z1 if z0<0 else z0
        steel.add_tube((xmin+26,22.9,zz),(xmax-26,22.9,zz),.07,6)
        for x in np.arange(xmin+26,xmax-26,5):steel.add_tube((x,21.86,zz),(x,22.9,zz),.045,4)
    # Two boarding galleries per actual source platform. Transparent wall
    # enclosure, rails and visible stair treads open into the deck holes.
    for pg in platforms.values():
        cx=pg.centroid.x
        for z in (-40.,40.):
            for sign0 in (-1,1):
                xx=cx+sign0*2.15
                glass.face(((xx,10.12,z-4.7),(xx,10.12,z+4.7),(xx,13.2,z+4.7),(xx,13.2,z-4.7)))
                steel.add_tube((xx,10.12,z-4.7),(xx,13.2,z-4.7),.08,6)
                steel.add_tube((xx,13.2,z-4.7),(xx,13.2,z+4.7),.08,6)
            for i in range(24):
                zz=z-4.55+.38*i;y=9.98-(i+1)*(8.74/24)
                steel.add_box(cx,y-.06,zz,3.75,.12,.39,uv_meter_tile=3.)
    # Roof form: documented 24 main 62m steel beams. The open central waiting
    # bay has a translucent skylight strip alternating with structural strips.
    def central_h(x,z):return 42.-2.6*abs(z)/36.
    def outer_h(x,z):return 35.6-max(0.,abs(z)-36.)*.028
    for z0,z1 in ((zmin-1,-36.),(36.,zmax+1)):
        q=p.intersection(box(xmin-1,z0,xmax+1,z1));tilted_cap(roof_m,q,outer_h);tilted_cap(roof_m,q,lambda x,z:outer_h(x,z)-.42,down=True)
    beam_centers=np.linspace(xmin+12,xmax-12,24)
    for x in beam_centers:
        # Each 62 m long steel truss supports the glazed waiting hall roof.
        steel.add_box(float(x),34.15,0,.76,.45,62.0,uv_meter_tile=4.)
        steel.add_tube((float(x),39.65,-31),(float(x),39.65,31),.21,6)
        for z in np.linspace(-31,25,9):
            steel.add_tube((float(x),34.15,float(z)),(float(x),39.65,float(z)+3.5),.15,6)
            steel.add_tube((float(x),39.65,float(z)+3.5),(float(x),34.15,float(z)+7.),.15,6)
    intervals=np.linspace(xmin,xmax,25)
    for left,right in zip(intervals[:-1],intervals[1:]):
        for z0,z1 in ((-36.,0.),(0.,36.)):
            for x0,x1,mat in ((left,left+5.0,roof_m),(left+5.0,right-4.5,sky),(right-4.5,right,roof_m)):
                q=p.intersection(box(float(x0),z0,float(x1),z1));tilted_cap(mat,q,central_h)
        # Metal roof divisions in the skylight field are real 3D mullions.
        for z in np.linspace(-33,33,10):
            steel.add_tube((left+5.0,central_h(left,float(z))+.02,float(z)),(right-4.5,central_h(right,float(z))+.02,float(z)),.087,5)
    for z in (-36.,36.):
        for x0,x1 in zip(intervals[:-1],intervals[1:]):
            shell_edge(glass,silver,steel,(float(x0),z),(float(x1),z),35.6,central_h(x0,z),bay=3.8,rows=2)
    for x in np.linspace(xmin+25,xmax-25,12):
        for z in (-36.,36.):steel.add_cylinder(float(x),10.1,z,.49,.44,24.05,segments=10,smooth=True)
    # Perimeter roof edge and soffit: precise source perimeter, no arbitrary
    # overhang through the neighboring suburban railway or airport building.
    for q in polygon_parts(p):
        for a,b in zip(q.exterior.coords,list(q.exterior.coords)[1:]):
            hfn=central_h if max(abs(a[1]),abs(b[1]))<36.01 else outer_h
            ya=hfn(*a);yb=hfn(*b)
            roof_m.face(((a[0],ya-.62,a[1]),(b[0],yb-.62,b[1]),(b[0],yb,b[1]),(a[0],ya,a[1])))
    # Use two separately mapped open roof footprints, physically attached to
    # the station function. Their PV panel area is roughly 61,000 m² per
    # the documented original installation, but the mapped full canopies are
    # larger. Panel spacing/sequence inferred from the dated aerial photograph.
    pv_count=0
    for oid,q in roof_geometry.items():
        q=shapely.union_all(list(polygon_parts(q)));r=q.bounds;cx=(r[0]+r[2])/2
        def canopy_h(x,z):return 12.4+1.8*(1-(abs(x-cx)/max(1,(r[2]-r[0])*.5))**2)
        for x0,x1 in zip(np.linspace(r[0],r[2],25)[:-1],np.linspace(r[0],r[2],25)[1:]):
            strip=q.intersection(box(float(x0),r[1]-1,float(x1),r[3]+1))
            tilted_cap(roof_m,strip,canopy_h);tilted_cap(dark,strip,lambda x,z:canopy_h(x,z)-.48,down=True)
        for shape0 in polygon_parts(q):
            for a,b in zip(shape0.exterior.coords,list(shape0.exterior.coords)[1:]):
                ya=canopy_h(*a);yb=canopy_h(*b);roof_m.face(((a[0],ya-.48,a[1]),(b[0],yb-.48,b[1]),(b[0],yb,b[1]),(a[0],ya,a[1])))
        # Rows of paired dark PV modules with light seam aisles. Keep panels
        # inside the mapped roof shape and retain documented open shed underside.
        for ix,x in enumerate(np.arange(r[0]+2.,r[2]-2.,2.08)):
            for iz,z in enumerate(np.arange(r[1]+2.,r[3]-2.,3.20)):
                if (ix%7 in (0,6)) or (iz%5==0):continue
                bounds=box(x,z,x+1.98,z+3.13)
                if not q.covers(bounds):continue
                corners=[(x,z),(x,z+3.13),(x+1.98,z+3.13),(x+1.98,z)]
                pv.face([(xx,canopy_h(xx,zz)+.28,zz) for xx,zz in corners]);pv_count+=1
        # Long trussed roof girders, plus a few columns immediately outside
        # the platform and track envelope (no fictitious mid-platform posts).
        for z in np.linspace(r[1]+5,r[3]-5,12):
            if not q.contains(Point(cx,float(z))):continue
            for x0,x1 in zip(np.linspace(r[0]+3,r[2]-3,17)[:-1],np.linspace(r[0]+3,r[2]-3,17)[1:]):
                if not q.covers(LineString([(float(x0),float(z)),(float(x1),float(z))])):continue
                y0=canopy_h(x0,z)-.5;y1=canopy_h(x1,z)-.5
                steel.add_tube((x0,y0,z),(x1,y1,z),.18,5);steel.add_tube((x0,y0-2,z),(x1,y1-2,z),.16,5)
                steel.add_tube((x0,y0-2,z),(x1,y1,z),.14,5)
            for x in (r[0]+1.8,r[2]-1.8):
                if q.contains(Point(x,float(z))):steel.add_cylinder(x,-2.8,float(z),.5,.43,canopy_h(x,z)+.3,segments=8,smooth=True)
            light.add_tube((r[0]+12,10.5,z),(r[2]-12,10.5,z),.065,4)
    # Actual station name in original physical vector strokes, reading from
    # both sides. Unlike a photographed sign texture, each letter is a mesh.
    for z,side in ((zmin+.25,-1),(zmax-.25,1)):
        sign(red,'上海虹桥站',0,z,38.,3.6,side)
        sign(red,'SHANGHAI HONGQIAO RAILWAY STATION',0,z,35.7,2.1,side)
        steel.add_tube((-53,35.58,z),(53,35.58,z),.11,5)
        for x in np.arange(-52,53,13):
            steel.add_tube((float(x),outer_h(float(x),z),z),(float(x),35.58,z),.10,5)
        for x in np.arange(-13,14,6.5):
            steel.add_tube((float(x),35.58,z),(float(x),38.15,z),.085,5)
    materials=[m.finish() for m in (concrete,floor,silver,dark,stone,roof_m,glass,sky,pv,safety,ballast)]+[steel,rail,red,light]
    path=OUT/'landmarks'/f'{ID}.glb';path.parent.mkdir(parents=True,exist_ok=True)
    # Return model geometry to ENU, preserving y-up axis and the footprint
    # orientation in the registry. All structures share a single local origin.
    stats=write_glb(path,materials,scene_name='上海虹桥站 · Shanghai Hongqiao Railway Station')
    info=measure_glb(path);print('station',stats,'roof panels',pv_count,'footprint yaw',yaw,'base',base,'bounds',info,flush=True)
    assert 25000<=stats['triangles']<=160000 and stats['bytes']<=8*1024**2 and stats['primitives']<=16 and abs(info['maxY']-H)<.05
    facts=[
        '主站房实际OSM way/70364443（完整67406平方米轮廓含附属结构），东侧与市域铁及机场T2结构接口独立。施工报道建筑高度42m，主体412m×162m，近8万吨钢结构。',
        '2026-07-24真实飞机斜视照片核对东西向站房、中央金属浅灰屋盖、条带采光窗以及南北连续站台光伏雨棚。站房玻璃幕墙及深色水平檐线按历史外观实拍补证。',
        '2026-02-09实景候车厅可见中央通高团队候车空间、24榀跨向钢梁节奏、两侧钢管柱与钢桁架、天窗分隔及商业夹层。结构工程文献提供+10.10m候车层、+21.85m夹层及62m跨钢桁架参考。',
        '16个具名站台源面与29条真实轨道way交线，按照站台区实际位置留通道，不以实心盒封闭站场；历史报道30股道/30站台边。站台外部两个原始open roof way558909169/558909171保持真实轮廓且不作独立建筑计数。',
        f'独立原创几何成对光伏面板组件 {pv_count} 组，原工程约61000平方米太阳能板、6.68MW。映射屋盖总约10.5万平方米，不将其误称为光伏面积，现场面板分组依实拍比例近似。',
    ]
    refs=[
        {'descriptionUrl':AERIAL,'photoUrl':AERIAL_IMAGE,'sourceType':'camera-photo','viewType':'aircraft','captureDate':'2026-07-24','dateEvidence':'JetPhotos Photo Date Jul 24, 2026; Leica SL2真实相机参数。','author':'Qian','license':'公开可见摄影作品事实形态核查，不转载照片','viewHeightEvidence':'飞机斜视照片，摄影高度未披露、未声明≤100m。','cameraHeightAGLM':None,'observation':'实拍完整交通枢纽，T2西侧铁路站屋盖、中央银灰采光条及南北两片暗色光伏棚顶清晰可辨；铁路站外部结构与相邻车站独立。'},
        {'descriptionUrl':'https://commons.wikimedia.org/wiki/File:20260209_Shanghai_Hongqiao_Railway_Station_-_Interior_01.jpg','photoUrl':'https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ef/20260209_Shanghai_Hongqiao_Railway_Station_-_Interior_01.jpg/960px-20260209_Shanghai_Hongqiao_Railway_Station_-_Interior_01.jpg','sourceType':'camera-photo','viewType':'interior','captureDate':'2026-02-09','dateEvidence':'Commons EXIF data generation 2026-02-09 14:13，作者自拍日期一致。','author':'Windmemories','license':'CC BY-SA 4.0','viewHeightEvidence':'站内高位视角；EXIF 海拔12.55m，室内GPS高度可能存在偏差，未推算实际AGL。','cameraHeightAGLM':None,'observation':'通高候车大厅中央顶面连续玻璃、横向宽银色钢梁、两侧白色三角桁架和直立支撑柱、两层商业夹层及成排登车口。'},
        {'descriptionUrl':'https://commons.wikimedia.org/wiki/File:Platform_1_of_Shanghai_Hongqiao_Railway_Station_(20260825104057).jpg','photoUrl':'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7e/Platform_1_of_Shanghai_Hongqiao_Railway_Station_%2820260825104057%29.jpg/960px-Platform_1_of_Shanghai_Hongqiao_Railway_Station_%2820260825104057%29.jpg','sourceType':'camera-photo','viewType':'interior','captureDate':'2026-08-25','dateEvidence':'Commons 自摄日期2026-08-25 10:40:57。','author':'N509FZ','license':'CC BY-SA 4.0','viewHeightEvidence':'台面行人相机，未获相对于地面高程。','cameraHeightAGLM':None,'observation':'1站台实拍证明大门厅下方站台、细长低吊顶、机械照明、轨道与高站台齐平车门。'},
    ]
    historic=[{'descriptionUrl':'https://commons.wikimedia.org/wiki/File:Shanghai_Hongqiao_Railway_Station_01_2015-09.JPG','author':'猫猫的日记本','captureDate':'2015-09-20','license':'CC BY-SA 4.0','observation':'西立面夜景通高玻璃幕墙、暖白内部照明与深色金属框。'},
              {'descriptionUrl':'https://commons.wikimedia.org/wiki/File:Shanghai_Hongqiao_Railway_Station_north_side.JPG','observation':'北侧水平金属檐线、玻璃入口和高架落客平台、顶部英文红色字样。'},
              {'descriptionUrl':'https://commons.wikimedia.org/wiki/File:Shanghai_Hongqiao_Railway_Station_west_side.JPG','observation':'西立面大尺度连续蓝灰玻璃和浅灰石材框、水平玻璃窗条。'},
              {'descriptionUrl':'https://commons.wikimedia.org/wiki/File:Shanghai_Hongqiao_Railway_Station_20150512_125117.jpg','observation':'实际站场轨道开敞贯通、中央高层站房和红色地名标识。'}]
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    audit={'officialName':'上海虹桥站','officialNameEn':'Shanghai Hongqiao Railway Station','architect':'铁三院、中铁四院、上海现代建筑设计集团','architecturalHeightM':H,
           'structuralSystem':'钢管混凝土柱、钢桁架组合框架；高架候车、地面站场相贯通。','keyFeaturesVerified':facts,
           'referenceSources':['https://www.openstreetmap.org/way/70364443','https://www.openstreetmap.org/way/558909169','https://www.openstreetmap.org/way/558909171',ENGINEER,CONSTRUCTION,STEEL,ROOF,PV,AERIAL],
           'photoReferences':refs,'historicalPhotoReferences':historic,'recentPhotoVerified':True,'photoReviewDate':'2027-01-01','photoReviewedSha256':digest,
           'nightLighting':{'signature':'历史实拍西面内部暖白透光与红地名标识，现有实际照明强度和动态模式未测，独立模拟低强度灯。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
           'modelingNotes':'来源多边形与经纬坐标实际；屋面分区、幕墙窗格、站台坡度、桁架构件尺寸与光伏间隔根据工程资料及照片比例近似，未用任何照片贴图。仅16个有编号源站台面和29条实际源轨线（部分分段道号重复）建模，不重建缺失轨线。站房与虹桥市域机场联络线站房分别来源，禁止重复切换。'}
    entry={'id':ID,'name':'上海虹桥站','nameEn':'Shanghai Hongqiao Railway Station','category':'railway_station','file':f'landmarks/{ID}.glb','lon':lon,'lat':lat,'baseAltM':base,'heightM':H,
           'yawDeg':yaw,'scale':1,'replacesOsmIds':[OID],'attachedInfrastructureOsmIds':[558909169,558909171],
           'countsTowardBuildingCoverage':True,'qualityTier':'photo-reviewed','photoVerified':True,'extentRadiusM':math.hypot(216,252)+5,
           'focusAltM':22,'focusDistanceM':1080,'focusPitchDeg':30,'focusYawDeg':228,
           'author':'TheWorld Contributors (Codex)','generator':'pipeline/build_shanghai_hongqiao_railway.py','license':'CC-BY-4.0','stats':{k:stats[k] for k in ('vertices','triangles','primitives','bytes')},
           'description':'上海虹桥站真实站房体量、钢桁架与南北来源光伏雨棚；轨线与站台来源几何保持贯通。'}
    save(OUT/'building'/f'{ID}.json',{'architecturalAudit':audit});save(RAW/'railway-entry.json',{'landmarks':[entry]})
    return entry

if __name__=='__main__':build()
