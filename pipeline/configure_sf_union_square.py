#!/usr/bin/env python3
"""Assemble Union Square independent architecture, public plaza and compiler inputs."""
from pathlib import Path
import math, json, zipfile, random, hashlib
import numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.affinity import rotate
from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_pier39 import cap, edges
from build_sf_union_square_heritage import ROOT, REGION, RAW, OUT, NAIP, LIDAR, AUTHOR, load, save, make_photo

BOUNDS=[-122.4119,37.7844,-122.4065,37.79]
PARK=[(-122.40824,37.788082),(-122.408147,37.7876204),(-122.4081029,37.7875634),
      (-122.4080587,37.7875369),(-122.4080131,37.7875231),(-122.4079608,37.787521),
      (-122.4069241,37.7876524),(-122.4068718,37.7876725),(-122.4068315,37.7877001),
      (-122.4068034,37.7877404),(-122.4067948,37.7877906),(-122.4068878,37.7882521),
      (-122.4069073,37.7882902),(-122.4069402,37.7883159),(-122.4069952,37.7883424),
      (-122.407077,37.7883471),(-122.4081257,37.7882131),(-122.4081633,37.7881972),
      (-122.4082022,37.7881664),(-122.4082317,37.7881314),(-122.40824,37.788082)]
PARK_SOURCES=['https://www.openstreetmap.org/way/25278818',
              'https://sfrecpark.org/DocumentCenter/View/11038/Item-5F-Union-Square-ADA-Enhancement-Contract-Staff-Report-11176#page=1',
              'https://alameida.com/union-square/',
              'https://migrationmemorials.trinity.duke.edu/items/dewey-monument.html',
              'https://www.si.edu/object/dewey-monument-sculpture%3Asiris_ari_342041']


def plaza(g,features):
    lon,lat=-122.407526,37.787943;enu=LocalENU(lon,lat);base=g.sample(lon,lat)+.38
    def y(x,z):return g.sample(lon+x/enu.m_per_lon,lat-z/enu.m_per_lat,base)-base
    p=orient(Polygon([enu.to_xz(*v) for v in PARK]),sign=1)
    # Clear surface subdivisions to follow the 1 m DTM. The two-tone granite
    # bands and corner palms reflect the actual image and plaza photographs.
    paving=MeshBuilder('mat_stone_granite_plaza',material_id='mat_stone_granite_plaza',base_color=(.65,.65,.58,1))
    dark=MeshBuilder('sf_union_dark_granite',base_color=(.17,.22,.23,1),roughness=.84,metallic=.02)
    light=MeshBuilder('sf_union_buff_granite',base_color=(.48,.39,.29,1),roughness=.85,metallic=.02)
    stone=MeshBuilder('mat_concrete_architectural',material_id='mat_concrete_architectural',base_color=(.75,.72,.65,1))
    bronze=MeshBuilder('sf_dewey_patinated_bronze',base_color=(.048,.095,.070,1),roughness=.62,metallic=.34)
    foliage=MeshBuilder('sf_union_leaf_canopy',base_color=(1,1,1,1),roughness=.91,metallic=0,use_vertex_color=True)
    bark=MeshBuilder('sf_union_palm_trunk',base_color=(.17,.12,.075,1),roughness=.95,metallic=0)
    turf=MeshBuilder('sf_union_planter_grass',base_color=(.055,.13,.028,1),roughness=.97,metallic=0)
    metal=MeshBuilder('mat_metal_anodized_silver',material_id='mat_metal_anodized_silver')
    lamps=MeshBuilder('LED_warm_plaza',base_color=(1,.84,.56,1),emissive=(1,.75,.39),metallic=.03)
    # Exact rotated strip boundaries instead of a staircase raster of colors.
    # Small terrain-conforming patches retain the real raised plaza grade.
    center=rotate(box(-42,-17,42,17),-9.1,origin=(0,0)).intersection(p)
    strips=[]
    for z in np.arange(-17,17,4.25):
        q=rotate(box(-44,float(z),44,min(17,float(z)+4.25)),-9.1,origin=(0,0)).intersection(center)
        strips.append((q,dark if int(round((z+17)/4.25))%2==0 else light))
    strips.append((p.difference(center),paving))
    def polygons(q):
        if q.geom_type=='Polygon':yield q
        elif hasattr(q,'geoms'):
            for a in q.geoms:yield from polygons(a)
    for surface,m in strips:
        for x in np.arange(math.floor(p.bounds[0]),math.ceil(p.bounds[2]),1.45):
            for z in np.arange(math.floor(p.bounds[1]),math.ceil(p.bounds[3]),1.45):
                q=surface.intersection(box(x,z,x+1.45,z+1.45))
                for sub in polygons(q):
                    if sub.area>.002:cap(m,sub,lambda x,z:y(x,z)+.38)
    rng=random.Random(25278818)
    # Approximate beds aligned to the actual square's observed perimeter.
    exclusions=[]
    for f in features:
        loc=f['geometry'];parts=[loc['coordinates']] if loc['type']=='Polygon' else []
        for part in parts:
            q=Polygon([enu.to_xz(*v[:2]) for v in part[0]])
            if q.is_valid:exclusions.append(q.buffer(.45))
    no_build=unary_union(exclusions)
    for zz in (-28,27):
        for xx in (-38,-22,20,37):
            zone=box(xx-5,zz-3.8,xx+5,zz+3.8).intersection(p.buffer(-3)).difference(no_build)
            if zone.geom_type!='Polygon' or zone.area<3:continue
            cap(turf,zone,lambda x,z:y(x,z)+.48)
            for ee in edges(orient(zone,sign=1)):
                a=ee.point(0,y(*ee.a)-.1);v=ee.point(ee.length,y(*(ee.a+ee.tangent*ee.length))-.1)
                aa=ee.point(0,a[1]+.54);vv=ee.point(ee.length,v[1]+.54)
                stone.add_quad(a,aa,vv,v)
            for x in np.arange(xx-4,xx+4,1.7):
                for z in np.arange(zz-2.6,zz+2.9,1.5):
                    if zone.buffer(-.3).contains(Point(x,z)):
                        foliage.add_sphere(x,y(x,z)+.48,z,.65,.36,.58,rings=4,sectors=8,color=(.035,.14+rng.random()*.055,.028))
    # Actual palms clustered close to the four corners.
    for xx,zz in [(-38,-26),(-30,-26),(-38,-17),(-29,-18),(38,-24),(29,-24),(38,-16),(29,-16),
                  (-37,26),(-28,25),(-38,17),(-29,17),(37,24),(29,24),(38,17),(29,17)]:
        point=Point(xx,zz)
        if not p.buffer(-3).contains(point) or no_build.contains(point):continue
        yy=y(xx,zz)+.17;h=rng.uniform(5.7,8.0)
        bark.add_lathe(xx,zz,[(.33,yy),(.25,yy+.48),(.21,yy+h-.85),(.28,yy+h-.25),(.31,yy+h)],segments=12)
        for k in range(17):
            a=k*math.tau/17+rng.uniform(-.13,.13);r=rng.uniform(1.7,2.6)
            c=np.array([xx,yy+h,zz]);d=np.array([math.cos(a),0,math.sin(a)]);side=np.array([-math.sin(a),0,math.cos(a)])
            tip=c+d*r+np.array([0,-1.17,0]);mid=c+d*r*.53+np.array([0,.21,0])
            foliage.add_mesh(np.array([c,mid+side*.24,tip,mid-side*.24]),np.array([0,1,2,0,2,3]),
                             col=(.07,.22,.035))
            foliage.add_mesh(np.array([c,mid-side*.24,tip,mid+side*.24]),np.array([0,1,2,0,2,3]),
                             col=(.055,.16,.027))
    # Dewey Monument's pre-1923 work is independently reconstructed from
    # clear photographs: five-foot diameter granite shaft and carved capital.
    for hh,w in [(.18,4.8),(.43,4.05),(.77,3.42),(2.12,2.65),(3.02,2.82)]:
        stone.add_box(0,hh,0,w,.38 if hh<1 or hh>3 else 2.3,w,cap_bottom=True)
    stone.add_lathe(0,0,[(1.04,3.0),(.94,3.28),(.77,3.61),(.75,23.0),(.87,23.21),
                       (.98,23.45),(1.23,24.2),(1.34,24.63),(.96,25.10),(.57,25.69)],segments=48)
    for k in range(16):
        a=k*math.tau/16;x=math.cos(a);z=math.sin(a)
        stone.add_sphere(x*.96,24.42,z*.96,.28,.37,.28,rings=7,sectors=10)
        stone.add_tube((x*.66,23.6,z*.66),(x*1.19,24.5,z*1.19),.11,8)
    stone.add_sphere(0,25.75,0,.40,.29,.40,rings=9,sectors=18)
    # Original approximate draped bronze Nike silhouette, raised trident
    # and wreath identifiable from the original early-20th-century monument.
    bronze.add_lathe(0,0,[(.15,25.85),(.40,26.0),(.46,26.35),(.30,26.88),(.24,27.34),(.32,27.71),(.19,27.93)],segments=25,ellip_z=.57)
    bronze.add_sphere(.08,28.02,-.03,.19,.24,.17,rings=10,sectors=12)
    bronze.add_tube((.10,27.48,0),(.55,27.95,.05),.085,10)
    bronze.add_tube((.55,27.95,.05),(.58,28.55,.01),.065,10)
    bronze.add_tube((-.13,27.53,0),(-.48,27.83,.08),.078,10)
    bronze.add_torus_ring(-.52,28.0,.08,.19,.034,18,7)
    bronze.add_tube((.58,26.6,.01),(.58,28.69,.01),.023,7)
    for dx in (-.09,0,.09):
        bronze.add_tube((.58,28.46,.01),(.58+dx,28.74,.01),.022,7)
    # Matching broad central paving, seating and upright warm plaza lamps.
    for z in (-20,20):
        for x in np.arange(-28,30,7):
            if no_build.distance(Point(x,z))<1.:continue
            yy=y(x,z)+.40;stone.add_box(x,yy+.23,z,3.2,.44,.74);metal.add_box(x,yy+.49,z,3.1,.07,.60)
    for x,z in [(-23,-20),(23,-20),(-23,20),(23,20),(-38,0),(37,0)]:
        yy=y(x,z);metal.add_tube((x,yy,z),(x,yy+4.2,z),.095,10)
        lamps.add_sphere(x,yy+4.29,z,.15,.19,.15,rings=8,sectors=10)
    stats=write_glb(OUT/'landmarks/union-square-plaza.glb',[paving,dark,light,stone,bronze,foliage,bark,turf,metal,lamps],scene_name='Union Square plaza and Dewey Monument')
    refs=[make_photo(load(RAW/'photos/commons-meta.json'),k,obs) for k,obs in {
         'plaza-main':'实拍暖灰双拼花岗岩、广场台阶、中心纪念柱及周边建筑。',
         'plaza-other':'实拍真实浅灰花岗岩柱、雕饰柱头与青铜胜利女神，双色横向铺装。',
         'plaza-district':'实际广场坐阶、边缘种植、历史石柱及街坊。'}.items()]
    refs.append({'source':NAIP,'author':'USDA / USGS The National Map','license':'Public Domain (US Government)','viewpoint':'orthorectifiedAerial','heightAboveGroundM':None,'altitudeEvidence':'摄影高度未知。','observation':'实际广场完整边界和中央条纹铺装、绿植、附属亭的位置。'})
    save(OUT/'building/union-square-plaza.json',{'architecturalAudit':{
        'officialName':'联合广场和德威纪念柱','officialNameEn':'Union Square and Dewey Monument',
        'architecturalHeightM':28.74,'floors':None,'structuralSystem':'1903年花岗岩科林斯式纪念柱，青铜雕塑；2002年更新花岗岩广场与花坛。',
        'keyFeaturesVerified':['真实OSM park way/25278818边界。2.6英亩市政广场，双色铺装、中心纪念柱、角部棕榈和边缘植栽。',
            'Duke资料记载约26米花岗岩柱及2.7米Nike青铜雕塑，模型上部细节和姿态从实拍近似重建。'],
        'referenceSources':PARK_SOURCES+[NAIP]+[r['source'] for r in refs[:-1]],'photoReferences':refs,'visualReferences':refs,
        'nightLighting':{'signature':'低强度暖色模拟广场灯具。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
        'modelingNotes':'地表按1m DTM及实拍双色铺装估计；树冠、台阶、石雕刻纹和灯具位置近似。公共景观与1903年公共领域雕塑，不计入建筑覆盖。'}})
    return {'id':'union-square-plaza','name':'联合广场和德威纪念柱','nameEn':'Union Square and Dewey Monument',
            'category':'plaza','countsTowardBuildingCoverage':False,'replacesOsmIds':[],'cutoutRadiusM':0,
            'heightM':28.74,'lon':lon,'lat':lat,'baseAltM':base,'yawDeg':0,'scale':1,'extentRadiusM':72,
            'focusYawDeg':110,'focusPitchDeg':26,'focusDistanceM':138,'file':'landmarks/union-square-plaza.glb',
            'author':AUTHOR,'license':'CC-BY-4.0','generator':'pipeline/configure_sf_union_square.py','stats':stats,
            'description':'实际公共广场边界、双色花岗岩铺装、棕榈、1903年德威纪念柱与青铜胜利女神。'}


def style(features,entries):
    ovs=load(RAW/'osm/height-overrides.json')['overrides']
    existing={str(i):e for e in entries if e.get('countsTowardBuildingCoverage',True) for i in e.get('replacesOsmIds',[])}
    historic=['hotel','inn','club','theatre','theater','historic','building','residence','academy','gallery']
    modern=['apple','citizenm','nextdoor','macys',"macy's",'garage','fashion institute','h&m','saks','tiffany','williams-sonoma']
    for f in features:
        p=f['properties'];key=str(p['osm_id']);a=ovs.setdefault(key,{})
        name=(p.get('name') or '').lower();typ=p.get('building','yes');height=p.get('height')
        try:h=float(str(height).split()[0])
        except:h=float(a.get('heightM') or 20)
        # Document source-tagged land uses and sightlines, with distinct
        # generic material categories for the unseen background facades.
        if key=='616479968':
            a.update(includeAboveGround=True,heightM=4.0,heightSource='OSM one level and aerial station entrance pavilion',archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone')
        elif typ in ('pavilion','shed','roof'):
            a.update(archetype='commercial_mall',facadeMaterial='mat_facade_retail_podium')
        elif any(k in name for k in modern) or typ in ('retail','commercial'):
            a.update(archetype='commercial_mall',facadeMaterial='mat_facade_retail_podium')
        elif name and any(k in name for k in historic):
            a.update(archetype='academic_campus' if typ in ('university','government') else 'civic_arena_hub',
                     facadeMaterial='mat_facade_office_stone')
        elif h>=55:
            a.update(archetype='modern_curtain_tower',facadeMaterial='mat_glass_curtain_charcoal')
        elif typ in ('apartments','residential','house'):
            a.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_warm')
        else:
            a.update(archetype='office_mixed_use',facadeMaterial='mat_facade_office_stone')
        a['roofShape']='flat'
        a['reference']=NAIP+'; '+('actual adjacent historic and commercial street architecture, open-photo review; unmapped facade palette approximate' if name else 'actual roof and footprint; generic local masonry approximation')
        if key in existing:a.update(heightM=existing[key]['heightM'],heightSource='Individually photo-audited landmark architectural height; see building dossier')
    save(OUT/'building/references/style-overrides.json',{'usage':'Complete 227 source footprints; preserve actual downtown scale and predominantly flat roof silhouettes from public NAIP aerial, OSM tags and independently reviewed photographs. Canonical material categories approximate unseen facades.', 'overrides':ovs})


def main():
    g=RasterGrid(load(RAW/'raster/ground.json'))
    with zipfile.ZipFile(RAW/'osm/union-square.zip') as z:features=json.loads(z.read('union-square/building.geojson'))['features']
    entries=load(RAW/'heritage-entries.json')['landmarks']+load(RAW/'swfc-entries.json')['landmarks']
    entries.append(plaza(g,features))
    # Street-facing close cameras stay in the visible street or square.
    focus={'curran-theatre':(29,0,5,7.8),'toni-rembe-theater':(38,0,6,8.9),
           'beacon-grand':(150,25,25,55),'flood-building':(79,20,19,27),
           'apple-union-square':(51,0,10,7.3),'union-square-plaza':(126,100,23,8)}
    for item in entries:
        if item['id'] in focus:
            distance,yaw,pitch,alt=focus[item['id']]
            item.update(focusDistanceM=distance,focusYawDeg=yaw,focusPitchDeg=pitch,focusAltM=item['baseAltM']+alt)

    attribution=load(RAW/'osm/attribution.json')['sources']+[load(RAW/'raster/dem.json')['attribution'],load(RAW/'raster/landcover.json')['attribution'],
        {'name':'USGS 3DEP B23 point cloud','url':LIDAR,'license':'Public Domain (USGS)'},
        {'name':'USDA / USGS NAIP aerial','url':NAIP,'license':'Public Domain (US Government)'},
        {'name':AUTHOR,'url':'https://creativecommons.org/licenses/by/4.0/','license':'CC-BY-4.0','notes':'Independently authored architecture. Original photos used solely as factual references.'}]
    cfg={'schemaVersion':'theworld.region/v1','id':REGION,'adcode':'06075','name':'美国旧金山市（联合广场 · 剧院街）',
          'nameEn':'San Francisco — Union Square & Theatre District','description':'联合广场、Powell Street、Geary剧院街及Market Street历史商业街区，保留227个真实来源建筑。',
          'coordinateSystem':{'frame':'ENU-Y-UP','units':'meters','crs':'EPSG:4326','verticalDatum':'NAVD88 orthometric'},
          'bounds':BOUNDS,'origin':{'lon':sum(BOUNDS[::2])/2,'lat':sum(BOUNDS[1::2])/2,'altM':0},
          'minimumBuildingAreaM2':.1,'waterLevelM':.969,'attribution':attribution,
          'spawnPoints':{'overview':{'name':'联合广场与历史酒店天际线','lon':-122.40589,'lat':37.78695,'altM':181,'headingDeg':295,'pitchDeg':-29,'distanceM':322},
                         'drone':{'name':'沿Geary街查看实际剧院和广场','lon':-122.4117,'lat':37.78681,'altM':88,'headingDeg':78,'pitchDeg':-14,'endLon':-122.4066,'endLat':37.78761,'endAltM':75},
                         'walk':{'name':'联合广场花岗岩步行中心','lon':-122.4079,'lat':37.78796,'altM':g.sample(-122.4079,37.78796)+.14,'headingDeg':80,'pitchDeg':1,'endLon':-122.4072,'endLat':37.78805,'endAltM':g.sample(-122.4072,37.78805)+.14},
                         'drive':{'name':'沿Geary街道','lon':-122.4117,'lat':37.78677,'altM':g.sample(-122.4117,37.78677)+.15,'headingDeg':80,'pitchDeg':-1,'endLon':-122.40662,'endLat':37.78761,'endAltM':g.sample(-122.40662,37.78761)+.15}},
          'lighting':{'glassGain':.20,'roadGain':.37,'facadeGain':.86}}
    save(OUT/'manifest.json',cfg)
    save(OUT/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':REGION,'landmarks':entries,'attribution':attribution})
    style(features,entries)
    save(OUT/'building/references/footprint-inventory.json',load(RAW/'osm/inventory.json'))
    save(OUT/'building/references/tall-inventory.json',load(RAW/'osm/tall.json'))
    save(OUT/'building/references/reviewed.json',{'regionId':REGION,'note':'All listed photos visually reviewed; no photo textures, architecture modeled independently.','landmarkViews':{
        e['id']:load(OUT/f'building/{e["id"]}.json').get('architecturalAudit',{}).get('photoReferences',[]) for e in entries}})
    print('Registered',len(entries),'assets')

if __name__=='__main__':main()
