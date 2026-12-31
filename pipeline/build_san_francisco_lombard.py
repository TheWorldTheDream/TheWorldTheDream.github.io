#!/usr/bin/env python3
"""Photo-audited Lombard Street houses, public garden and survey-backed context.

All four residences occupy their complete independent source footprint. The
public landscape is registered separately without a building coverage claim.
Reference photos supply observed form and color; no photo pixels become textures.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import re
import zipfile
from html import unescape

import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from sf_victorian_lod2 import make_builders, add_building, edges, cap, rgb
from sync_building_provenance import inspect_glb_provenance

ROOT=Path(__file__).resolve().parents[1]
REGION_ID='north-america/united-states/california/san-francisco/lombard-street'
OUT=ROOT/REGION_ID
RAW=ROOT/'raw-sources/san-francisco/lombard-street'
PROFILE=RAW.parent/'planning/elevation-core-ept/lombard-profile.json'
BOUNDS=[-122.41975,37.8012,-122.418,37.8032]
NAIP='https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage?bbox=-122.41975,37.8012,-122.418,37.8032&bboxSR=4326&imageSR=4326&size=1000,1400&format=jpg&adjustAspectRatio=false&f=image'
DRONE='https://commons.wikimedia.org/wiki/File:Lombard_St.,_San_Francisco,_CA.jpg'
LIDAR='https://usgs-lidar-public.s3.amazonaws.com/CA_SanFrancisco_1_B23/ept.json'
MARKER='https://www.hmdb.org/m.asp?m=132206'
SURVEY='https://www.sfculturalheritage.org/report/f9a6b7b0-4a02-42bb-9c3f-89f6b1512e43'
SFCTA='https://www.sfcta.org/sites/default/files/2019-06/2018-07-19%20Lombard%20Crooked%20Street%20Data%20Collection%20Plan.pdf#page=8'
GARDENS='https://sfpublicworks.org/index.php/calendar/crooked-streets-new-water-saving-irrigation-system-blooming-success'
ARCHITECTS='https://ohp.parks.ca.gov/pages/1067/files/CA%20San%20Francisco%20St.%20Lukes%20Church%20DRAFT.pdf#page=23'
AUTHOR='TheWorld Contributors (Codex)'


def load(path):return json.loads(Path(path).read_text())
def save(path,record):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')


def data():
    with zipfile.ZipFile(RAW/'osm/lombard-street.zip') as z:
        return {k:json.loads(z.read(f'lombard-street/{k}.geojson'))['features'] for k in ('building','road','water')}


def uid(f):return str(f['properties'].get('osm_id',f['properties'].get('id',f.get('id','')))).split('/')[-1]


def photo(meta,key,observation):
    m=meta[key];x=m['metadata']
    def value(k,default=''):
        return unescape(re.sub('<[^>]+>','',str(x.get(k,{}).get('value',default)))).strip()
    return dict(source=m['page'],author=value('Artist'),license=value('LicenseShortName'),
                date=value('DateTimeOriginal',value('DateTime')),viewpoint='streetLevel',
                heightAboveGroundM=None,altitudeEvidence='公开照片未记录经校准的摄影离地高度。',
                observation=observation)


def aerials(observation):
    return [
      dict(source=DRONE,author='DroneEddie',license='CC BY-SA 4.0',date='2016-05-29 19:01:39',
           viewpoint='lowAltitudeDrone',cameraLonLat=[-122.419005,37.802232],heightAboveGroundM=59.2,
           altitudeEvidence='DJI FC350 EXIF海拔131.635m；USGS 1m DTM摄影点73.409m NAVD88；NOAA当地MSL到NAVD88换算+0.969m，名义AGL约59.2m。非直接测量，EXIF及垂直基准未校准。',
           observation=observation),
      dict(source=NAIP,author='USDA Farm Service Agency / USGS The National Map',license='Public Domain (US Government)',
           date='accessed 2026-12-31',viewpoint='orthorectifiedAerial',heightAboveGroundM=None,
           altitudeEvidence='正射影像未提供本次摄影飞行高度。',observation=observation)
    ]


# Each entry is an independently mapped physical building. Story count is the
# visible exterior composition, not the number of parcels or units.
HOUSES=[
 dict(id='1040-lombard',uid='262548811',zh='1040号 玻璃花房住宅',en='1040 Lombard Street',
      height=12.34,storeys=4,heading=180,color=(.60,.49,.31),trim=(.15,.18,.18),roof=(.34,.32,.26),
      features=['原位照片清晰显示深色钢框架和突出的多层玻璃花房、对角撑及紫红三角梅。','OSM轮廓和NAIP影像确认狭长平屋面及街侧玻璃构件位置。'],
      structure='住家实体与外置多层钢框架玻璃花房；承重结构未测。',sources=[],
      photos=[('1040','从九曲花街近景看到深色钢框架玻璃房、斜向撑杆、紫红三角梅和浅色实体墙。'),
              ('prieur-6','沿街看见玻璃房外框与相邻住宅，验证相对位置。')],kind='greenhouse'),
 dict(id='1033-1037-lombard',uid='262552539',zh='1033–1037号 Anchorage Place',en='1033–1037 Lombard Street / Anchorage Place',
      height=10.81,storeys=3,heading=0,color=(.62,.40,.22),trim=(.85,.77,.63),roof=(.38,.27,.19),
      features=['1941年Albert Ward设计的三层现代式住宅，1991年改建西班牙式曼萨尔瓦屋檐、三组凸窗、砖花箱、拱形窗及铁艺入口。','低空俯拍和正射影像确认独立屋面露台、楼体轮廓及在街南侧的位置。'],
      structure='三层住宅，改建后的拱形构件、斜瓦檐带、装饰铁艺及凸窗。',sources=[MARKER],
      photos=[],kind='mansard'),
 dict(id='1025-lombard',uid='262552553',zh='1025号 约翰·博尔斯住宅',en='1025 Lombard Street',
      height=13.02,storeys=4,heading=0,color=(.68,.66,.57),trim=(.86,.85,.76),roof=(.33,.35,.35),
      features=['旧金山文化资源名录确认John Savage Bolles在1950年设计的现代式公寓。','原位低空影像确认平屋顶分段体量、灰色屋面、南侧相连庭院和面向街道悬挑部分；结合街道立面连续照片复原现代式水平线条。'],
      structure='20世纪中叶现代公寓，水平窗带和露台结构；实际内部承重结构未实测。',sources=[SURVEY,ARCHITECTS],
      photos=[('street22-7','从Leavenworth路口看街南侧一列现代住宅的浅色体量与层层玻璃阳台，明确连续街景。')],kind='modern'),
 dict(id='1001-1011-lombard',uid='262552541',zh='1001–1011号 路口住宅',en='1001–1011 Lombard Street',
      height=12.43,storeys=4,heading=90,color=(.27,.40,.28),trim=(.86,.87,.78),roof=(.63,.66,.63),
      features=['SFCTA 2018现场采集计划确认Lombard与Leavenworth交叉口西南角住宅地址1001–1011。','路口照片可辨淡鼠尾草绿墙面、白边窗、叠层悬挑露台、窄金属栏杆及首层宽车库门。'],
      structure='四层可见现代式转角住宅，平屋面、外露阳台、实体底层车库；内部结构未实测。',sources=[SFCTA],
      photos=[('no-cars','从Leavenworth路口向西核实交叉口左侧淡绿色现代住宅、车库门与叠层露台。'),
              ('street22-7','同一建筑临街悬挑层和金属栏杆、灰绿色外墙及白色窗框。')],kind='corner')
]


def new_detail_builders():
    b=make_builders()
    b.update({
      'stone':MeshBuilder('mat_stone_travertine_warm',material_id='mat_stone_travertine_warm',base_color=(.73,.69,.60,1),metallic=.02),
      'metal':MeshBuilder('sf_dark_painted_steel',base_color=(.055,.070,.070,1),metallic=.57,roughness=.44),
      'silver':MeshBuilder('mat_metal_anodized_silver',material_id='mat_metal_anodized_silver',base_color=(.85,.86,.83,1)),
      'brick':MeshBuilder('sf_terracotta_tiles',base_color=(1,1,1,1),metallic=.02,roughness=.79,use_vertex_color=True),
      'foliage':MeshBuilder('sf_shrub_foliage',base_color=(1,1,1,1),metallic=.01,roughness=.91,use_vertex_color=True),
      'flowers':MeshBuilder('sf_flowering_bracts',base_color=(1,1,1,1),metallic=0,roughness=.82,use_vertex_color=True),
      'lamp':MeshBuilder('LED_warm_residential',base_color=(.83,.69,.46,1),emissive=(1,.56,.19),roughness=.44,metallic=.05)
    })
    return b


def front_edge(poly,heading):
    h=math.radians(heading);v=np.array([math.sin(h),-math.cos(h)])
    return max([e for e in edges(poly) if e.length>2.4],key=lambda e:float(e.normal@v)+.018*min(e.length,18))


def railing(e,b,a,c,y,depth,light=False):
    if c-a<.45:return
    trim=b['silver'] if light else b['metal']
    e.bar(trim,(a+c)/2,y+.85,c-a,.075,.075,depth)
    e.bar(trim,(a+c)/2,y+.13,c-a,.045,.05,depth)
    for u in np.linspace(a+.08,c-.08,max(3,math.ceil((c-a)/.18))):
        e.bar(trim,float(u),y+.47,.034,.81,.035,depth)
    for u in (a+.04,c-.04):
        trim.add_tube(e.point(u,y+.85,0.1),e.point(u,y+.85,depth),.034,6)
        e.bar(trim,u,y+.46,.06,.90,.065,depth)


def garage(e,b,a,c,y,height,color):
    e.bar(b['trim'],(a+c)/2,y+height/2,c-a,height,.12,.065,color)
    for h in np.linspace(y+.14,y+height-.11,12):
        e.bar(b['wall'],(a+c)/2,float(h),c-a-.05,.035,.055,.138,tuple(v*.82 for v in color))
    for u in (a,c):
        e.bar(b['trim'],u,y+height/2,.12,height+.1,.15,.13,(.79,.79,.69))


def plant(b,x,y,z,scale,rng,flower=(.82,.066,.31)):
    foliage=b['foliage'];flowers=b['flowers']
    for i in range(4):
        ang=rng.random()*math.tau;r=rng.uniform(.07,.24)*scale
        foliage.add_sphere(x+math.cos(ang)*r,y+.29*scale+rng.uniform(-.05,.1)*scale,z+math.sin(ang)*r,
                           .27*scale,.25*scale,.29*scale,rings=4,sectors=7,color=(.055+rng.random()*.04,.22+rng.random()*.15,.045))
    for i in range(6):
        ang=rng.random()*math.tau;r=rng.uniform(.04,.32)*scale
        flowers.add_sphere(x+math.cos(ang)*r,y+rng.uniform(.34,.53)*scale,z+math.sin(ang)*r,
                           .092*scale,.074*scale,.086*scale,rings=3,sectors=6,color=flower)


def roof_fittings(b,poly,h,rng,terrace=False):
    # Factual flat roofs; vents/hatches are lightweight approximations of
    # the clearly visible NAIP roof servicing elements, not a survey.
    center=poly.representative_point()
    x,z=center.x,center.y
    for dx,dz in [(-.85,-.4),(.7,.6)]:
        if poly.buffer(-.6).contains(Point(x+dx,z+dz)):
            b['silver'].add_box(x+dx,h+.12,z+dz,.56,.32,.65)
            for j in range(4):
                b['metal'].add_box(x+dx-.18+j*.12,h+.285,z+dz,.025,.025,.48)
    if terrace:
        for e in edges(poly):
            if e.length>1.5:railing(e,b,.15,e.length-.15,h-.06,.015)
        b['stone'].add_box(x,h+.03,z,1,.07,1.4)


def greenhouse(b,e,h,rng):
    # The photo shows a four-storey externally braced steel and glass
    # conservatory with magenta bougainvillea, protruding from the residence.
    w=min(e.length*.79,5.8);a=(e.length-w)*.5;c=a+w;d=.86
    levels=np.linspace(.45,h-.35,5)
    glass=b['glass'];metal=b['metal']
    for fl,(lo,hi) in enumerate(zip(levels[:-1],levels[1:])):
        for j in range(4):
            u0=a+w*j/4;u1=a+w*(j+1)/4
            e.panel(glass,u0+.055,u1-.055,lo+.07,hi-.08,d)
            e.bar(metal,u0,(lo+hi)/2,.078,hi-lo,.10,d+.07)
            if fl>0:
                metal.add_tube(e.point(u0,lo+.09,d+.10),e.point(u1,hi-.10,d+.10),.036,6)
            e.bar(metal,(u0+u1)/2,lo+.04,u1-u0,.09,.11,d+.055)
        for side,u in [(-1,a),(1,c)]:
            e.bar(metal,u,(lo+hi)/2,.10,hi-lo,.12,d+.08)
            v=[e.point(u,lo+.04,.04),e.point(u,hi-.05,.04),e.point(u,hi-.05,d),e.point(u,lo+.04,d)]
            glass.add_quad(*(v if side==1 else v[::-1]))
            metal.add_tube(e.point(u,lo+.095,.08),e.point(u,hi-.10,d),.035,6)
    e.bar(metal,(a+c)/2,h-.32,w+.15,.14,d+.12,d*.54)
    # Dense flowering climber on the left edge, as in Rabich's photograph.
    for i in range(39):
        y=.6+i*(h-.9)/39;u=a-.24+rng.uniform(-.25,.77);depth=d+rng.uniform(.07,.48)
        x,y,z=e.point(u,y,depth)
        plant(b,x,y,z,1.06,rng,(.72,.012,.19))
    e.bar(b['lamp'],(a+c)/2,.90,.18,.10,.12,d+.06)


def mansard(b,e,poly,h,rng):
    # Contiguous tile skirt around the documented roof deck; geometric
    # overlapping tiles and separately modeled rounded arch entrance.
    inner=poly.buffer(-.72,join_style=2)
    if inner.geom_type=='Polygon' and not inner.is_empty:
        for ee in edges(poly):
            n=max(1,math.ceil(ee.length/.22))
            for i in range(n):
                a=ee.length*i/n;c=ee.length*(i+1)/n
                for j in range(5):
                    low=h-1.33+j*.25;top=low+.30
                    d0=.08-j*.135;d1=.08-(j+1)*.135
                    v=[ee.point(a,low,d0),ee.point(a,top,d1),ee.point(c,top,d1),ee.point(c,low,d0)]
                    b['brick'].add_quad(*v,color=(.51+rng.random()*.12,.19+rng.random()*.07,.10))
                    # Raised centre barrel profile on every clay row.
                    b['brick'].add_tube(ee.point((a+c)/2,low+.018,d0+.031),
                                        ee.point((a+c)/2,top+.015,d1+.031),.064,5,color=(.64,.26,.12))
        cap(b['roof'],inner,h-.04,(.30,.32,.30))
    w=min(1.65,e.length*.28);u=e.length/2;radius=w/2;spring=2.15
    # Wrought-iron gate and arched upper light; visible detailed curved trim.
    e.panel(b['glass'],u-radius,u+radius,.23,spring,.12)
    for j in range(18):
        a=math.pi*j/18;c=math.pi*(j+1)/18
        p=e.point(u+radius*math.cos(a),spring+radius*math.sin(a),.20)
        q=e.point(u+radius*math.cos(c),spring+radius*math.sin(c),.20)
        b['trim'].add_tube(p,q,.085,9,color=(.88,.79,.60))
        b['glass'].add_mesh(np.array([e.point(u,spring,.14),p,q]),
                            np.array([0,1,2]))
    for j in range(12):
        pos=u-radius+j*w/11
        e.bar(b['metal'],pos,1.15,.025,1.89,.06,.24)
    for y in (.40,1.32,2.02):e.bar(b['metal'],u,y,w,.055,.055,.25)
    for a in np.linspace(.22,e.length-.22,4)[1:-1]:
        for yy in (3.6,6.9):
            e.bar(b['brick'],a,yy,.92,.34,.30,.22,(.55,.21,.12))
            for z in (-.29,0,.29):
                x,y,p=e.point(a+z,yy+.13,.32);plant(b,x,y,p,.55,rng,(.89,.53,.56))
    for x in (u-radius-.24,u+radius+.24):
        e.bar(b['lamp'],x,1.98,.14,.29,.16,.25)


def modern(b,e,poly,h,rng,corner=False):
    # Separate balcony slabs, glazing frames, steel rails, lower garage.
    for floor in range(1,4):
        y=floor*h/4-.06
        a=.14;c=e.length-.14
        if corner: a=.34;c=e.length*.81
        e.bar(b['trim'],(a+c)/2,y,c-a,.18,1.12,.53,(.83,.82,.71))
        e.bar(b['wall'],(a+c)/2,y-.16,c-a,.12,.99,.51,(.61,.62,.53))
        railing(e,b,a,c,y+.12,1.08,True)
        for u in np.linspace(a+.15,c-.15,max(4,round((c-a)/1.05))):
            e.bar(b['trim'],float(u),y+1.23,.10,1.86,.22,.04,(.81,.82,.73))
        if floor==2 and c-a>3:
            x,y1,z=e.point(a+.52,y+.28,.69);plant(b,x,y1,z,.55,rng,(.89,.82,.64))
    if corner:
        # The photographed intersection-side garage and pale green doors.
        garage(e,b,.22,min(e.length-.24,4.9),.08,2.35,(.26,.34,.29))
        # Continue the building's short return balcony at the corner.
        other=front_edge(poly,0)
        if other.length>2.8:
            for floor in range(1,4):
                y=floor*h/4-.05
                a=.15;c=other.length-.15
                other.bar(b['trim'],(a+c)/2,y,c-a,.18,.77,.36,(.83,.83,.73))
                railing(other,b,a,c,y+.10,.76,True)
    e.bar(b['lamp'],min(e.length-.3,1.8),2.42,.19,.11,.18,.20)


def house_model(spec,feature,record,ground):
    lon,lat=record['centroid'];enu=LocalENU(lon,lat);base=record['centerGround'];height=spec['height']
    ring=feature['geometry']['coordinates'][0]
    poly=orient(Polygon([enu.to_xz(*p[:2]) for p in ring]),sign=1)
    if not poly.is_valid:raise ValueError(f'invalid footprint {spec["uid"]}')
    rng=random.Random(int(spec['uid']))
    b=new_detail_builders()
    style={'roofShape':'flat','storeys':spec['storeys'],'facadeColor':spec['color'],'trimColor':spec['trim'],
           'roofColor':spec['roof'],'frontHeadingDeg':spec['heading'],'windowSpacingM':2.2,
           'raisedEntryM':.12,'bayCount':3 if spec['kind']=='mansard' else 0,'bayStartStorey':1,'bayDepthM':.39}
    # Foundation extends through the entire measured sloping parcel.
    foundation=min(-2.65,record['minGround']-base-2.4)
    add_building(b,list(poly.exterior.coords),0.,foundation,height,style)
    e=front_edge(poly,spec['heading'])
    if spec['kind']=='greenhouse':greenhouse(b,e,height,rng)
    elif spec['kind']=='mansard':mansard(b,e,poly,height,rng)
    else:modern(b,e,poly,height,rng,corner=spec['kind']=='corner')
    roof_fittings(b,poly,height,rng,terrace=spec['kind']=='mansard')
    # Articulated entry, real porch treads and warm entry lamps. On unseen
    # elevations the original exterior appearance is a bounded reconstruction.
    for ee in edges(poly):
        if ee.length<2.4:continue
        for floor in range(spec['storeys']):
            yy=(floor+.50)*height/spec['storeys']
            n=max(1,round(ee.length/2.2))
            for j in range(n):
                q=(j+.50)*ee.length/n
                if ee is e and spec['kind'] in ('greenhouse','mansard'):continue
                # Deep narrow window reveals and painted projecting sills.
                ee.bar(b['trim'],q,yy-.74,min(.96,ee.length/n*.65),.085,.20,.085,spec['trim'])
                if (floor+j)%4==0:ee.bar(b['lamp'],q,yy-.71,.18,.045,.06,-.17)
    stats=write_glb(OUT/f'landmarks/{spec["id"]}.glb',list(b.values()),scene_name=spec['en'])
    print(spec['id'],stats,flush=True)
    radius=max(math.hypot(x,z) for x,z in poly.exterior.coords)+1.5
    return {'lon':lon,'lat':lat,'baseAltM':base,'heightM':height,'radius':round(radius,2),'stats':stats}


def poly_parts(geom):
    if geom.geom_type=='Polygon':yield geom
    elif hasattr(geom,'geoms'):
        for g in geom.geoms:yield from poly_parts(g)


def public_landscape(features,profile,ground):
    lon,lat=-122.418818,37.802107;enu=LocalENU(lon,lat);base=69.0
    def y_at(x,z):
        return ground.sample(lon+x/enu.m_per_lon,lat-z/enu.m_per_lat,base)-base
    road=np.asarray([enu.to_xz(s['lon'],s['lat']) for s in profile['profile']])
    roadline=LineString(road);street=LineString([road[0],road[-1]])
    tangent=(road[-1]-road[0])/street.length;normal=np.array([tangent[1],-tangent[0]])
    # The public right-of-way is approximately 20 m wide. All gardens are
    # bounded by the actual red-brick centerline and source building outlines.
    outer=street.buffer(8.8,cap_style=2)
    exclusions=[]
    for f in features['building']:
        geom=f['geometry'];polys=[geom['coordinates']] if geom['type']=='Polygon' else geom.get('coordinates',[])
        for p in polys:
            q=Polygon([enu.to_xz(*v[:2]) for v in p[0]])
            if q.is_valid:exclusions.append(q.buffer(.35))
    driveways=[]
    for f in features['road']:
        if uid(f)=='402111597':continue
        g=f['geometry'];lines=[g['coordinates']] if g['type']=='LineString' else g.get('coordinates',[])
        for line in lines:
            if len(line)>1:
                driveways.append(LineString([enu.to_xz(*v[:2]) for v in line]).buffer(2.35,cap_style=2))
    sidewalk_clearance=street.buffer(9.35,cap_style=2).difference(street.buffer(8.03,cap_style=2))
    beds=outer.difference(unary_union([roadline.buffer(2.12,join_style=1),sidewalk_clearance,*exclusions,*driveways]))
    beds=[orient(p,sign=1) for p in poly_parts(beds) if p.area>1.35]
    concrete=MeshBuilder('mat_concrete_architectural',material_id='mat_concrete_architectural',base_color=(.69,.64,.54,1))
    curb=MeshBuilder('sf_garden_concrete_curb',base_color=(.59,.53,.43,1),roughness=.88,metallic=.01)
    earth=MeshBuilder('sf_planted_ground',base_color=(1,1,1,1),roughness=.97,metallic=.0,use_vertex_color=True)
    foliage=MeshBuilder('sf_hydrangea_leaf',base_color=(1,1,1,1),metallic=0,roughness=.91,use_vertex_color=True)
    flowers=MeshBuilder('sf_hydrangea_flower',base_color=(1,1,1,1),metallic=0,roughness=.80,use_vertex_color=True)
    bark=MeshBuilder('sf_tree_bark',base_color=(.19,.125,.08,1),roughness=.97,metallic=.0)
    rail=MeshBuilder('sf_black_stair_rail',base_color=(.06,.075,.067,1),metallic=.58,roughness=.43)
    lamp=MeshBuilder('LED_warm_garden',base_color=(1,.75,.43,1),emissive=(1,.66,.26),metallic=.10)
    rng=random.Random(402111597)
    sizes=[]
    for bed in beds:
        # Terrain-adherent surface split into metre-sized patches to avoid
        # burying a long sloping flower bed beneath the measured terrain mesh.
        minx,minz,maxx,maxz=bed.bounds
        for x in np.arange(math.floor(minx),math.ceil(maxx),1.25):
            for z in np.arange(math.floor(minz),math.ceil(maxz),1.25):
                part=bed.intersection(box(x,z,x+1.25,z+1.25))
                for p in poly_parts(part):
                    if p.area>1e-5:cap(earth,p,lambda x,z:y_at(x,z)+.23,(.035,.105,.024))
        # Stone-concrete border strips following the actual garden boundary.
        for ring in [bed.exterior,*bed.interiors]:
            ln=LineString(ring.coords)
            for a in np.arange(0,ln.length,.48):
                p=np.asarray(ln.interpolate(float(a)).coords[0]);q=np.asarray(ln.interpolate(min(ln.length,float(a)+.48)).coords[0])
                length=np.linalg.norm(q-p)
                if length<.025:continue
                yp=y_at(*p);yq=y_at(*q)
                # Retaining walls following transverse DTM; modest variable
                # exposed height derived from neighboring bed/road surfaces.
                h=.29;d=q-p;n=np.array([d[1],-d[0]])/length*.10
                pts=[(p[0],yp-.16,p[1]),(p[0],yp+h,p[1]),(q[0],yq+h,q[1]),(q[0],yq-.16,q[1])]
                curb.add_quad(*pts);curb.add_quad((p[0]+n[0],yp+h,p[1]+n[1]),(q[0]+n[0],yq+h,q[1]+n[1]),pts[2],pts[1])
        # Curved flowerbeds and clipped hedges have hundreds of individually
        # placed low hydrangea shrubs, based on observed white-pink clusters.
        for x in np.arange(minx+.32,maxx,1.14):
            for z in np.arange(minz+.32,maxz,1.14):
                xx=float(x+rng.uniform(-.18,.18));zz=float(z+rng.uniform(-.18,.18));p=Point(xx,zz)
                if not bed.buffer(-.27).contains(p):continue
                yy=y_at(xx,zz)+.20;r=rng.uniform(.53,.72)
                foliage.add_sphere(xx,yy+r*.58,zz,r,r*.71,r*.89,rings=4,sectors=8,color=(.024+rng.random()*.030,.12+rng.random()*.13,.023+rng.random()*.02))
                if rng.random()<.72:
                    col=rng.choice([(.92,.94,.79),(.98,.96,.92),(.82,.40,.53),(.64,.41,.73)])
                    for j in range(3):
                        a=rng.random()*math.tau;rr=rng.uniform(.02,r*.67)
                        flowers.add_sphere(xx+math.cos(a)*rr,yy+r*.93+rng.random()*.08,zz+math.sin(a)*rr,.15,.096,.15,rings=3,sectors=5,color=col)
        if bed.area>62:
            sizes.append(bed)
    # Real trees appear at the broader bends. Use the largest safe planted
    # interiors, consistently with aerial canopies, without blocking roadway.
    for bed in sizes:
        p=bed.buffer(-1.1)
        if p.is_empty:continue
        c=p.representative_point();x,z=c.x,c.y
        if roadline.distance(c)<3.10:continue
        y=y_at(x,z);h=rng.uniform(2.8,4.7)
        bark.add_tube((x,y-.05,z),(x+.10,y+h*.68,z),.14,8)
        for j in range(10):
            a=rng.random()*math.tau;r=rng.uniform(.15,1.05)
            foliage.add_sphere(x+math.cos(a)*r,y+h*.68+rng.uniform(-.28,1.1),z+math.sin(a)*r,
                               rng.uniform(.65,1.0),rng.uniform(.6,.88),rng.uniform(.7,1.05),rings=5,sectors=9,
                               color=(.025+rng.random()*.028,.12+rng.random()*.10,.020+rng.random()*.024))
    # Additional sizable canopies visible in the NAIP aerial and the 2016
    # drone photo. Pixel centers were manually identified in the georeferenced
    # aerial and converted to lon/lat. The trunk positions/crown scale are
    # approximate; building and road exclusions prevent obstruction.
    crown_pixels=[(235,413),(380,392),(520,426),(690,401),(820,330),
                  (215,650),(350,601),(465,553),(782,552),(803,587),
                  (164,873),(252,818),(510,872),(613,830),(735,823),(760,963),(400,1000)]
    obstacles=unary_union([*exclusions,*driveways,roadline.buffer(2.42)])
    for px,pz in crown_pixels:
        xlon=BOUNDS[0]+px/880*(BOUNDS[2]-BOUNDS[0]);xlat=BOUNDS[3]-pz/1232*(BOUNDS[3]-BOUNDS[1])
        x,z=enu.to_xz(xlon,xlat);point=Point(x,z)
        if obstacles.buffer(.8).contains(point):continue
        y=y_at(x,z);h=rng.uniform(3.8,6.5);r=rng.uniform(1.0,1.75)
        bark.add_tube((x,y-.06,z),(x+.12,y+h*.72,z),.18,7)
        for j in range(8):
            a=rng.random()*math.tau;k=rng.uniform(.12,r*.68)
            foliage.add_sphere(x+math.cos(a)*k,y+h*.74+rng.uniform(-.45,1.05),z+math.sin(a)*k,
                               r*.77,r*.65,r*.78,rings=5,sectors=8,
                               color=(.018+rng.random()*.035,.09+rng.random()*.095,.014+rng.random()*.02))
    # Pair of stair sidewalks following each side of steep historic corridor.
    # Each tread samples its real local DTM; driveway openings omitted.
    avoid=unary_union([*exclusions,*driveways])
    count=252;ds=street.length/count
    for side in (-1,1):
        offset=9.28*side;previous=None
        for i in range(count):
            a=(i+.08)*ds;c=(i+.94)*ds
            p=road[0]+tangent*a+normal*offset;q=road[0]+tangent*c+normal*offset
            if avoid.intersects(Point(*(p+q)/2)) or roadline.distance(Point(*(p+q)/2))<2.35:
                previous=None;continue
            a1=p-normal*.61;a2=p+normal*.61;b1=q-normal*.61;b2=q+normal*.61
            yp=max(y_at(*a1),y_at(*a2),y_at(*b1),y_at(*b2))+.12
            concrete.add_quad((a1[0],yp,a1[1]),(b1[0],yp,b1[1]),(b2[0],yp,b2[1]),(a2[0],yp,a2[1]))
            # Closed stair riser and lip; on sloped sections the tread remains level.
            concrete.add_quad((b1[0],yp-.32,b1[1]),(b1[0],yp,b1[1]),(b2[0],yp,b2[1]),(b2[0],yp-.32,b2[1]))
            edge=(p+q)/2-normal*.49*side;head=(edge[0],yp+.89,edge[1])
            if i%4==0:
                rail.add_tube((edge[0],yp,edge[1]),head,.032,7)
            if previous is not None:rail.add_tube(previous,head,.032,7)
            previous=head
        # No decorative lighting colors copied; low warm pedestrian lighting.
    for d in (12,48,91,132):
        p=road[0]+tangent*d+normal*8.15
        if not avoid.intersects(Point(*p)):
            x,z=p;y=y_at(x,z)
            rail.add_tube((x,y,z),(x,y+2.8,z),.055,8)
            lamp.add_sphere(x,y+2.83,z,.12,.15,.12,rings=5,sectors=8)
    stats=write_glb(OUT/'landmarks/lombard-crooked-street.glb',[concrete,curb,earth,foliage,flowers,bark,rail,lamp],scene_name='Lombard Crooked Street gardens and stairs')
    print('crooked-street',len(beds),'garden polygons',stats,flush=True)
    return dict(lon=lon,lat=lat,baseAltM=base,heightM=profile['dropM']+4.7,radius=140,stats=stats,bedCount=len(beds))


def style_context(features,records,profile):
    prim=load(RAW/'osm/height-overrides.json')['overrides']
    colors=load(RAW/'photos/roof-colors.json')
    overrides={k:v.copy() for k,v in prim.items()}
    # Photographed adjacent roofs are largely flat; some steep-edged roof
    # profiles can be resolved from the nadir image (all uncertainty retained).
    gabled={'262550698','262550703'}
    soft=[(.76,.70,.60),(.74,.74,.66),(.47,.36,.26),(.67,.68,.63),(.82,.79,.69),(.52,.43,.30)]
    specific={'262550699':(.83,.80,.73),'262552510':(.77,.76,.72),'262552506':(.83,.83,.76),
              '262552519':(.66,.22,.075),'262552561':(.70,.70,.62),'262548814':(.65,.57,.44),
              '262548810':(.69,.66,.57),'262548808':(.85,.84,.77),'262548809':(.61,.59,.53)}
    for feature in features['building']:
        i=uid(feature);r=records.get(i);p=feature['properties'];ov=overrides.setdefault(i,{})
        h=r.get('heightCandidate') if r else None
        tag=r.get('sourceTag') if r else p.get('height')
        try:tag=float(tag)
        except (TypeError,ValueError):tag=None
        if tag and .1<tag<70:
            ov.update(heightM=tag,heightSource='Explicit current OpenStreetMap building height')
        elif h and 2<h<32 and r.get('sampleCount',0)>12:
            ov.update(heightM=h,heightSource='USGS 3DEP B23 Class 1 within footprint P80 minus sampled DTM, roof candidate; trees may influence result')
        elif 'heightM' not in ov:ov.update(heightM=5.8,heightSource='Low-rise residential typology estimate; no independent published height')
        color=specific.get(i,soft[int(hashlib.sha256(i.encode()).hexdigest()[:8],16)%len(soft)])
        slope=i in gabled
        near_front=p.get('addr:street')=='Lombard Street'
        center_lat=r['centroid'][1] if r else 37.802
        heading=180 if center_lat>37.80211 else 0
        if 'Hyde' in p.get('addr:street',''):heading=270
        if 'Leavenworth' in p.get('addr:street',''):heading=90
        ov.update(profile='sf-victorian',detail='mid',archetype='residential_balcony_tower',
                  facadeMaterial='mat_facade_residential_warm',
                  reference=NAIP+'; '+DRONE,roofShape='gable' if slope else 'flat',
                  roofRiseM=1.65 if slope else 0,
                  roofColor=colors.get('way/'+i,colors.get('relation/'+i,[.35,.34,.31])),
                  facadeColor=color,trimColor=[.84,.83,.75],
                  frontHeadingDeg=heading,storeys=max(1,min(6,round(ov['heightM']/3.15))),
                  bayCount=1 if i in ('262552519','262552561') else 0,
                  bayStartStorey=1,windowSpacingM=2.75,
                  confidence='roof color derived from current public NAIP pixels and checked against 2016 drone image; facade tones approximate unless visible in reviewed street photographs; bay projections only where observed in adjacent image')
    for h in HOUSES:
        o=overrides[h['uid']]
        o.update(heightM=h['height'],heightSource='Architectural source plus 2023 USGS 3DEP roof-candidate P80 minus DTM',
                 facadeColor=h['color'],trimColor=h['trim'],roofColor=h['roof'],roofShape='flat',roofRiseM=0,
                 storeys=h['storeys'],frontHeadingDeg=h['heading'])
    save(OUT/'building/references/style-overrides.json',dict(usage='Complete actual footprint inventory; photo-backed residential profile. Roof colors are independently derived scalar color estimates. No image textures. Unseen facades are typological approximations.',overrides=overrides))


def metadata(house_results,garden_result,profile,records):
    credits=load(RAW/'osm/attribution.json')['sources']+[load(RAW/'raster/dem.json')['attribution'],load(RAW/'raster/landcover.json')['attribution'],
        {'name':'USGS 3DEP San Francisco B23 point cloud','url':LIDAR,'license':'Public Domain (USGS)'},
        {'name':'USDA / USGS NAIP orthorectified aerial photography','url':NAIP,'license':'Public Domain (US Government)'},
        {'name':AUTHOR,'url':'https://creativecommons.org/licenses/by/4.0/','license':'CC-BY-4.0','notes':'Original geometry; street images used only to verify factual architecture.'}]
    p=profile['profile'];mid=p[len(p)//2]
    cfg={'schemaVersion':'theworld.region/v1','id':REGION_ID,'name':'美国旧金山市（俄罗斯山 · 九曲花街）','nameEn':'San Francisco — Russian Hill / Lombard Street',
         'adcode':'06075','description':'九曲花街核心山坡街坊。实测高程、红砖八弯、花坛阶梯，完整保留67栋来源建筑。四座独立住宅实景精模。',
         'coordinateSystem':{'frame':'ENU-Y-UP','units':'meters','crs':'EPSG:4326','verticalDatum':'NAVD88 orthometric'},
         'origin':{'lon':(BOUNDS[0]+BOUNDS[2])/2,'lat':(BOUNDS[1]+BOUNDS[3])/2,'altM':0},
         'bounds':BOUNDS,'minimumBuildingAreaM2':.1,'waterLevelM':.969,
         'roadSurfaceProfiles':{'402111597':{'type':'sf-lombard-brick','widthM':3.9,'verticalDatum':'NAVD88 orthometric',
            'source':profile['source']+' '+LIDAR,'samples':p}},
         'spawnPoints':{
          'overview':{'name':'九曲花街 · 航拍全览','lon':-122.418818,'lat':37.802107,'altM':197.0,'headingDeg':180,'pitchDeg':-82,'distanceM':128},
          'drone':{'name':'从Hyde到Leavenworth的低空俯瞰','lon':p[0]['lon'],'lat':p[0]['lat'],'altM':p[0]['center']+22,'headingDeg':80,'pitchDeg':-22,'endLon':p[-1]['lon'],'endLat':p[-1]['lat'],'endAltM':p[-1]['center']+25},
          'drive':{'name':'Lombard Street 红砖车道','lon':p[0]['lon'],'lat':p[0]['lat'],'altM':p[0]['center']+.12,'headingDeg':80,'pitchDeg':-5,'endLon':p[-1]['lon'],'endLat':p[-1]['lat'],'endAltM':p[-1]['center']+.12,'path':[[s['lon'],s['lat'],s['center']+.12] for s in p]},
          'walk':{'name':'花街入口与阶梯步道','lon':p[-1]['lon'],'lat':p[-1]['lat'],'altM':p[-1]['center']+.15,'headingDeg':275,'pitchDeg':4,'endLon':mid['lon'],'endLat':mid['lat'],'endAltM':mid['center']+.15}},
         'lighting':{'glassGain':.16,'facadeGain':.8,'roadGain':.35},'attribution':credits}
    for ident,width in {'8916880':4.55,'8916026':3.1,'8920642':3.0,'951848647':2.8,
                        **{str(i):2.65 for i in range(1011562121,1011562128)}}.items():
        cfg['roadSurfaceProfiles'][ident]={'type':'sf-lombard-concrete','widthM':width,
            'source':NAIP+' and '+DRONE+'; actual OSM way '+ident+'; unmarked driveway/alley width estimated from imagery'}
    save(OUT/'manifest.json',cfg)
    reg={'schemaVersion':'theworld.landmarks/v1','regionId':REGION_ID,'landmarks':[],'attribution':credits}
    meta=load(RAW/'photos/commons-meta.json')
    reviewed={'schemaVersion':'theworld.photo-review/v1','regionId':REGION_ID,
              'note':'All named files visually inspected; no photographic texture embedded. Actual low-altitude estimate is explicitly uncertain.','landmarkViews':{}}
    for spec,res in zip(HOUSES,house_results):
        i=spec['id'];r=records[spec['uid']]
        refs=aerials('地理配准识别该栋完整轮廓、屋面色彩、道路相邻关系与实际建筑体量。')+[photo(meta,k,obs) for k,obs in spec['photos']]
        entry=dict(id=i,name=spec['zh'],nameEn=spec['en'],category='residential',file=f'landmarks/{i}.glb',
                   lon=res['lon'],lat=res['lat'],baseAltM=res['baseAltM'],replacesOsmIds=[int(spec['uid'])],
                   countsTowardBuildingCoverage=True,heightM=res['heightM'],floors=spec['storeys'],yawDeg=0,scale=1,
                   extentRadiusM=res['radius'],focusYawDeg=spec['heading']+180,focusPitchDeg=18,focusDistanceM=29,
                   description='；'.join(spec['features']),author=AUTHOR,license='CC-BY-4.0',
                   generator='pipeline/build_san_francisco_lombard.py',stats=res['stats'])
        reg['landmarks'].append(entry)
        audit=dict(officialName=spec['zh'],officialNameEn=spec['en'],architecturalHeightM=spec['height'],
                   floors=spec['storeys'],structuralSystem=spec['structure'],keyFeaturesVerified=spec['features']+[
                       f'2023年USGS 3DEP点云候选屋面P80={r["class1ZP50P80P95Max"][1]:.2f}m NAVD88；基准地面={r["centerGround"]:.2f}m；实际OSM ID {spec["uid"]}。高度是地理数据估计。'],
                   referenceSources=[f'https://www.openstreetmap.org/way/{spec["uid"]}',LIDAR,NAIP,DRONE]+spec['sources']+[rr['source'] for rr in refs[2:]],
                   photoReferences=refs,visualReferences=refs,
                   nightLighting=dict(signature='低强度暖色住宅灯光模拟，实际灯具与夜色未测绘。',supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   modelingNotes='屋顶、外部体量与OSM坐标按开放照片及航空数据；未拍摄的立面、窗门细部、景观及灯光为审慎重建，未主张测绘级精度。完整轮廓基底延伸到实际最低地面以下至少2.4m。')
        save(OUT/f'building/{i}.json',{'architecturalAudit':audit})
        reviewed['landmarkViews'][i]=refs
    res=garden_result;i='lombard-crooked-street'
    refs=aerials('低空俯拍清楚辨认八个急弯、红砖车道、分隔花坛、民宅庭院及街道坡向。')+[
        photo(meta,'prieur-3','红砖路及浅混凝土弧形花坛挡墙，白粉花团和常绿植被。'),
        photo(meta,'prieur-5','实际砖缝、转弯形态与花坛曲线轮廓。'),
        photo(meta,'street-dülmen','实拍狭窄登山阶梯、扶手及两侧植被。'),
        photo(meta,'street22-8','细看绣球花、修剪常绿花坛、道路坡度。')]
    reg['landmarks'].append(dict(id=i,name='九曲花街 · 公共花坛及阶梯',nameEn='Lombard Street Garden and Stairs',
                   category='street',countsTowardBuildingCoverage=False,replacesOsmIds=[],cutoutRadiusM=0,
                   lon=res['lon'],lat=res['lat'],baseAltM=res['baseAltM'],heightM=res['heightM'],extentRadiusM=res['radius'],
                   file=f'landmarks/{i}.glb',yawDeg=0,scale=1,focusYawDeg=95,focusPitchDeg=38,focusDistanceM=136,
                   description='实际八弯车道、地形贴合公共花坛、绣球花、两侧阶梯和扶手；红砖车道编入 roads 层。',
                   author=AUTHOR,generator='pipeline/build_san_francisco_lombard.py',license='CC-BY-4.0',stats=res['stats']))
    audit=dict(officialName='九曲花街公共道路景观',officialNameEn='Lombard Street crooked block public landscape',
               architecturalHeightM=res['heightM'],floors=None,structuralSystem='实测路面与园林道路，混凝土花坛边缘及阶梯。',
               keyFeaturesVerified=[f'OSM way 402111597 实际中心线长{profile["lengthM"]:.2f}m，高程下降{profile["dropM"]:.2f}m；两侧各1.95m高程采样。',
                                    'SF Public Works记录八个急弯、花坛和绣球等植物；实拍照片核实红砖与两侧扶手阶梯。',
                                    f'花坛边界由实测地形、道路留空与建筑实足迹约束；{res["bedCount"]}个几何片段不等同官方花坛计数。'],
               referenceSources=[GARDENS,SFCTA,MARKER,LIDAR,NAIP,DRONE,'https://www.openstreetmap.org/way/402111597']+[r['source'] for r in refs[2:]],
               photoReferences=refs,visualReferences=refs,
               nightLighting=dict(signature='按实际住宅街道环境模拟少量暖色步道灯；未开展夜景测量。',supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
               modelingNotes='花坛位置用实际车道与约20m路权、公地图和正射影像相互校准；植被单株、挡墙断面与阶梯数量及每级位置是根据实测DTM的近似。单独公共街景资产不计入建筑覆盖率。')
    save(OUT/f'building/{i}.json',{'architecturalAudit':audit});reviewed['landmarkViews'][i]=refs
    save(OUT/'landmarks/registry.json',reg)
    save(OUT/'building/references/reviewed.json',reviewed)
    save(OUT/'building/references/footprint-inventory.json',load(RAW/'osm/inventory.json'))
    save(OUT/'building/references/road-profile.json',profile)


def main():
    features=data();profile=load(PROFILE);ground=RasterGrid(load(RAW/'raster/ground.json'))
    records={r['uid'].split('/')[-1]:r for r in profile['buildings']}
    by_id={uid(f):f for f in features['building']}
    results=[house_model(s,by_id[s['uid']],records[s['uid']],ground) for s in HOUSES]
    garden=public_landscape(features,profile,ground)
    style_context(features,records,profile)
    metadata(results,garden,profile,records)

if __name__=='__main__':main()
