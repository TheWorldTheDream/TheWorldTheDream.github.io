#!/usr/bin/env python3
"""Build the inland Martin Place detail in Sydney after OSM and DTM preparation.
From the repository root: python pipeline/build_sydney_martin_place.py
Requires numpy, shapely and osmium. All visual references live in reviewed.json.
"""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
from shapely.geometry import shape

from build_region import LocalENU, RasterGrid
import build_sydney_martin_place_landmarks as geo
from gltf_util import MeshBuilder, write_glb

RAW=Path('raw-sources/sydney/martin-place')
OUT=Path('oceania/australia/new-south-wales/sydney/martin-place')
REF=OUT/'building/references'
ARCHIVE=RAW/'osm/martin-place.zip'
CREDIT='TheWorld contributors (Codex)'
LICENSE='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'
SCRIPT='pipeline/build_sydney_martin_place.py'


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def save(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


# Source ID, slug, Chinese / English, completion, yaw, camera azimuth, historic
# height / storeys if outside the tower census. Tower heights read at build time.
SITES={
    geo.gpo:(282238525,'general-post-office','悉尼邮政总局','Sydney General Post Office',1891,173.62,161,80,5),
    geo.bank:(386563356,'50-martin-place','马丁广场50号 · 原州储蓄银行','50 Martin Place · former State Savings Bank',1928,-5.55,-16,56,12),
    geo.mlc:(386563349,'mlc-building','原互惠人寿大厦','MLC Building · 42–46 Martin Place',1938,-5.95,22,61,12),
    geo.stephens:(588857918,'st-stephens','圣斯蒂芬联合教堂','St Stephen’s Uniting Church',1935,83.64,86,36,2),
    geo.centre:(548822770,'25-martin-place','马丁广场25号 · MLC中心','25 Martin Place · MLC Centre',1977,-5.8,-145,None,None),
    geo.deutsche:(232513268,'deutsche-bank-place','德意志银行广场','Deutsche Bank Place',2005,-5.92,126,None,None),
    geo.elizabeth:(1241501338,'1-elizabeth','伊丽莎白街1号','1 Elizabeth',2024,-6.68,21,None,None),
    geo.capita:(232507334,'castlereagh-centre','卡斯尔雷中心','Castlereagh Centre · Capita Centre',1989,-5.72,73,None,None),
    geo.angel:(409035198,'angel-place','安琪尔广场','Angel Place',2000,-6.06,72,None,None),
    geo.colonial:(386563348,'52-martin-place','马丁广场52号','52 Martin Place · Colonial State Bank',1986,-5.24,34,None,None),
    geo.tal:(1590014073,'363-george-street','乔治街363号','George Place · 363 George Street',1999,-6.04,67,None,None),
    geo.chifley:(152583188,'8-chifley','奇夫利广场8号','8 Chifley',2013,-6.21,-134,None,None),
    geo.sixty:(386563351,'60-martin-place','马丁广场60号','Sixty Martin Place',2019,-5.85,43,None,None),
    geo.iag:(386563854,'388-george-street','乔治街388号','388 George Street · IAG House',1976,-6.04,-50,None,None),
    geo.market:(1241502813,'39-martin-place','马丁广场39号','39 Martin Place',2024,-5.94,-149,None,None),
    geo.one:(544415840,'1-martin-place','马丁广场1号新楼','1 Martin Place · modern tower',1999,-6.36,152,None,None),
    geo.bnp:(335699134,'60-castlereagh-street','法国巴黎银行中心','BNP Paribas Centre · 60 Castlereagh Street',1999,-5.82,-105,None,None),
}
PARTS={548822770:52751202,409035198:544415845,386563348:618200545,
       1590014073:335699129,386563854:386563852,335699134:618221458}
NOTES={
    geo.gpo:('a4 d0 d6 d9 a5 one0',
        'Sandstone arcade along Martin Place, round-headed upper windows, carved entrance bay, four clock faces and green copper lantern on a high square tower.',
        '砂岩拱廊沿马丁广场连续展开，钟楼四面设表盘，顶部加设绿色铜亭。',
        'Masonry post office. Circa 73 m tower and 80 m with pole. The adjacent narrow OSM strip at Pitt Street forms the east return. Individual statuary simplified into stone relief.',
        'Warm clock faces and amber arcades visible in the dusk view.',['https://en.wikipedia.org/wiki/General_Post_Office,_Sydney']),
    geo.bank:('c1 c4 c6 c7 t8 elizabeth5',
        'Red stone arcade below a giant order of fluted Ionic columns and heavy projecting cornices. The 2014 office conversion added a rounded glazed rooftop lantern.',
        '红色石基上立着巨大的爱奥尼亚柱，圆角玻璃顶棚来自2014年办公改造。',
        'Heritage bank with later glazed extension. Approximate height includes the roof extension. The historic banking chamber and added office levels are counted separately.',
        'Inferred entry lanterns and soft cornice lighting.',['https://www.multiplex.global/projects/50-martin-place/']),
    geo.mlc:('a9 a7 a1',
        'Art Deco sandstone piers and inset window strips rise from a dark retail plinth. An asymmetric corner crown carries the historic MLC lettering.',
        '砂岩立柱间嵌有连续窗带，立面一角升起带有MLC字样的装饰艺术风格塔冠。',
        'Steel frame, twelve levels. Approximately 46 m main wall plus 15 m crown. Figurative sculpture represented in simplified relief.',
        'Inferred entry lanterns, occupied rooms and warm crown accents.',['https://en.wikipedia.org/wiki/MLC_Building,_Sydney']),
    geo.stephens:('a10 a11 a12 sixty0',
        'Gothic tracery, pointed paired entrances with raised steps, low pitched roof and copper spire. The church opens onto Macquarie Street.',
        '教堂朝向麦考利街，双尖拱门上方为花格窗，铜尖塔高于两侧扶壁。',
        'Stone-faced nave and lower hall. The city heritage study describes a spire approximately 36 m high. OSM 15 m better describes the main walls. Two principal spaces inferred.',
        'Inferred stair lamps and narrow traceried-window light.',
        ['https://www.ssms.org.au/our-building.html','https://meetings.cityofsydney.nsw.gov.au/Data/Central%20Sydney%20Planning%20Committee/20150219/Agenda/Attachment-B14_Heritage-Impact_St-Stephens-Church.pdf#page=36']),
    geo.centre:('e0 e2 e3 e7 t5',
        'The octagonal white concrete tower alternates long and short bands of recessed glazing. Below it, curved shopfronts and the flared circular Commercial Travellers Club frame the plaza.',
        '八角形白色混凝土塔楼上设内凹窗带，脚下是弧形商业裙楼及菌伞状的商旅俱乐部。',
        'Concrete perimeter frame. Architectural record takes precedence over the 67-level OSM part. Parent has only two levels tagged. Club and terraces are part of this one asset.',
        'Intermittent desk lights, entrance and terrace soffits inferred.',['https://en.wikipedia.org/wiki/25_Martin_Place']),
    geo.deutsche:('db2 db5 db6 deutsche1 square2',
        'The offset service core and open base carry stepped glass offices. The silver structural grid continues as an open, triangulated roof frame and twin spires.',
        '偏置核心筒与玻璃办公层上方，银色网架沿屋顶逐级升起，收至一对细长尖杆。',
        'The 160 m map height approximates enclosed floors. The 240 m architectural height includes the open superstructure. Occupied storeys differ from the architectural register count.',
        'Dusk photo shows blue bands crossing the exposed upper braces. Red obstruction lamps and office lights estimated.',
        ['https://www.fosterandpartners.com/news/foster-and-partners-completes-its-first-tower-in-australia-deutsche-bank-place-phillip-st-sydney']),
    geo.elizabeth:('elizabeth0 elizabeth1 elizabeth2 elizabeth5',
        'Continuous curved glazing over the station, rounded corners and a retreating upper shoulder behind the old bank roof. Silver rails follow the changing floor plates.',
        '银色水平檐带绕过圆角玻璃幕墙，上部弧线逐层内收，俯瞰旧银行的玻璃屋顶。',
        'Station overbuild. Progressive reduction of floor plates approximates the compound curves. Engineering joints and the station below street level omitted.',
        'Inferred room and station entrance lighting.',[]),
    geo.capita:('cap1 cap3 cap4 cap6',
        'A pale exposed frame and large diagonal braces span the Castlereagh Street elevation. The roof truss rises above the occupied floors.',
        '浅色框架与巨型斜撑横跨卡斯尔雷街一侧，屋顶桁架向上收拢。',
        'Exposed bracing at the atrium. The 158 m map tag is lower than the published architectural height. The open mast and canopy are estimated from the skyline.',
        'Inferred warm entrance, atrium lights and aviation lamp.',['https://www.seidler.net.au/?id=28']),
    geo.angel:('angel0 angel1 angel2 angel3',
        'Sandstone Pitt Street base with ribbed masonry, paired rectangular doors and dark projecting canopies. Reflective panels climb to a set-back blade above the roof.',
        '皮特街一侧以横向分缝的砂岩墙面和双雨篷收住街角，上部为带金属竖肋的玻璃塔楼。',
        'Tower placed on the western mapped part. Low street frontage and upper roof blade fitted to views from Pitt Street.',
        'Thin strips under both entrance canopies are visible in close view.',['https://office.mirvac.com/angelplace']),
    geo.colonial:('fifty1 fifty2 t8',
        'A bronze-brown vertical screen over dark glazing recedes in steps above a low base and the Martin Place station entry.',
        '深色玻璃间分布着古铜色竖肋，顶部呈阶梯状，临街石墙与车站入口相邻。',
        'The parent 15 m and nested parts up to 108 m conflict with the architectural record. The seven mapped strips set the relative profile. Project height is 148 m.',
        'Warm station soffits and isolated rooms inferred.',[]),
    geo.tal:('tal2 tal3 tal5',
        'A narrow glazed portal cuts through the low cream stone frontage, below paired office bays divided by prominent silver uprights and horizontal light bands.',
        '浅色石材裙楼入口上方，高楼分成两列玻璃窗带，由银色竖框分隔。',
        'Footprint set by the 33-storey mapped part. Entry portal, rear returns and rooftop plant simplified.',
        'Warm entry canopy and isolated office lights inferred.',[]),
    geo.chifley:('chif1 chif3 chif5 chif6 eight1',
        'East and west red X frames, a shaded five-storey public void, suspended foyer, a deep intermediate terrace and louvred horizontal screens.',
        '东西两面有红色交叉钢撑，底层挑空通高五层，中央留有退进式露台。',
        'RSHP steel sway frame with south service core. OSM 38 levels conflicts with the published 24. Elevated lobby and terrace represented separately.',
        'Dusk views support the brightly lit suspended soffit and lit office clusters.',
        ['https://rshp.com/projects/office/8-chifley/']),
    geo.sixty:('sixty0 square2',
        'Overhanging glass wall above the adjacent church, pale external sunshades, a rising slanted edge and the split mechanical roof.',
        '玻璃幕墙向教堂上方悬挑，浅色水平遮阳板与斜边相交，顶部设分区机房。',
        'The projection grows from above the spire height. Exact profile, horizontal reach, plant and unseen western wall are estimates from the oblique view.',
        'Inferred stair, lobby and desk lighting.',[]),
    geo.iag:('nrma0 nrma1 nrma5 nrma6',
        'The diagonal glass office face rises behind a curving street pavilion. Heavy horizontal bands and stone end piers frame the long blue-glass elevation.',
        '斜向蓝玻璃立面由浅色端柱与横梁包围，转角商业裙楼采用多层曲线挑檐。',
        'OSM parent marked Queen Victoria Building is misnamed. Address 388 George Street and office part locate IAG House. Later retail pavilion included.',
        'Dusk photograph shows a brightly lit curved pavilion with softly occupied upper offices.',[]),
    geo.market:('t0 t5 t7 t8 t13',
        'Pleated glass reveals and rounded terracotta corners frame the station podium. The darker office wall steps back toward a tall rear blade.',
        '赤陶色圆角裙楼包围锯齿形折窗，深色玻璃办公层从街道界面后退。',
        'Tzannes describes 28 levels, as mapped. The public high-rise inventory counts 31. Upper setback and service screen geometry fitted from street and high views.',
        'Entrance soffits and office lighting interpreted from visible openings.',['https://tzannes.com.au/projects/39-martin-place/']),
    geo.one:('one0 one1 one5 d6',
        'A recessed vertical slot divides two metal-framed office bays behind the post office. The lighter projecting crown clears the old clock tower.',
        '邮政总局后方是两片以金属框分格的玻璃立面，中央留竖向凹槽，顶部为浅色挑檐。',
        'The parcel includes the roof behind the post office. The position of the modern tower is estimated from the clock axis and frontage width.',
        'Dusk photographs support clusters of office light behind the lit historic clock.',[]),
    geo.bnp:('bnp0 bnp5',
        'A bright deep canopy and patterned metal grille frame the street entrance. Stepped stone office bays surround the projecting central glass slot.',
        '入口挑篷上设金属格栅，玻璃窗带在石材壁柱之间向上延伸，屋顶为椭圆形。',
        'The ellipse and stepped office body use mapped parts. OSM vertical subdivisions of 15, 81 and 93 m rescaled to a 104 m architectural top. Upper roof is not visible in street photographs.',
        'Entry lights inferred under the metal canopy.',[]),
}


# Mapped pedestrian centreline and tree points become the public forecourt of
# the closest plaza building. Keep walking surfaces away from vehicle ribbons.
PROMENADE={3188360:geo.gpo,252133054:geo.centre,1218920587:geo.bank,
           1065433978:geo.colonial,524527024:geo.sixty}


def read_plaza(bounds):
    import osmium
    from shapely.geometry import LineString,Point

    class Survey(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.trees=[]
            self.paths={}

        def node(self,node):
            lon,lat=node.location.lon,node.location.lat
            if bounds[0]<lon<bounds[2] and bounds[1]<lat<bounds[3] and node.tags.get('natural')=='tree':
                self.trees.append([node.id,lon,lat])

        def way(self,w):
            if w.id in PROMENADE and w.tags.get('highway')=='pedestrian':
                self.paths[w.id]=[(n.lon,n.lat) for n in w.nodes]

    data=Survey()
    data.apply_file(str(RAW.parent/'planning/Sydney.osm.pbf'),locations=True)
    assert set(data.paths)==set(PROMENADE)
    o=LocalENU(151.2096,-33.8675)
    objects={PROMENADE[uid]:dict(uid=uid,line=line,trees=[]) for uid,line in data.paths.items()}
    curves={fn:LineString([o.to_xz(*p) for p in s['line']]) for fn,s in objects.items()}
    for uid,lon,lat in data.trees:
        p=Point(o.to_xz(lon,lat))
        f=min(curves,key=lambda x:curves[x].distance(p))
        if curves[f].distance(p)<16.6:objects[f]['trees'].append((uid,lon,lat))
    return objects


def forecourt(palette,survey,origin,ground,yaw):
    from shapely.geometry import LineString
    c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
    def local(lon,lat):
        x,z=origin.to_xz(lon,lat)
        return complex(x*c-z*s,x*s+z*c)

    def vertex(p):
        lon=origin.lon0+(p.real*c+p.imag*s)/origin.m_per_lon
        lat=origin.lat0-(p.imag*c-p.real*s)/origin.m_per_lat
        return (p.real,ground.sample(lon,lat)-origin.alt0+.174,p.imag)

    path=LineString([(q.real,q.imag) for q in (local(*p) for p in survey['line'])])
    n=round(path.length/2.45)
    strip=[]
    # Fixed crossfall direction avoids a folded paving strip at the short
    # dogleg by Macquarie Street. Each centreline location remains unchanged.
    axis=complex(*path.coords[-1])-complex(*path.coords[0])
    side=axis*1j/abs(axis)
    for d in np.linspace(0,path.length,n+1):
        p=complex(*path.interpolate(d).coords[0])
        strip.append([vertex(p+side*u) for u in (-9.46,-9.07,-6,-3,0,3,6,9.07,9.46)])
    for a,b in zip(strip,strip[1:]):
        for j in range(8):
            mesh=palette.grey if j in (0,7) else palette.paving
            mesh.add_quad(a[j+1],b[j+1],b[j],a[j])
    if survey['trees']:
        palette.trees=MeshBuilder('mat_foliage_canopy_lush',base_color=(.45,.56,.33,1))
    for uid,lon,lat in survey['trees']:
        x,y,z=vertex(local(lon,lat))
        h=4.36+(uid%13)*.23
        palette.dark.add_cylinder(x,y-.77,z,.184,.13,h+.77,segments=7)
        for j in range(3):
            a=2*math.pi*j/3+uid%6
            dx,dz=math.cos(a),math.sin(a)
            palette.dark.add_tube((x,y+h*.67,z),(x+dx,y+h,z+dz),.085,5)
            palette.trees.add_sphere(x+dx,y+h+.52,z+dz,1.63,2.13,1.66,4,6)
    return max(abs(complex(x,z)) for x,_,z in strip[0]+strip[-1])+9


def configure(ground,inventory):
    rs=load(RAW.parent/'planning/raster-summary.json')
    osm=inventory['sources'][0]
    credits=[dict(name='© OpenStreetMap contributors via BBBike Sydney',license='ODbL-1.0',
                  url=osm['attribution'],source=osm['url'],sha256=osm['sha256'],
                  notes='Building and road geometries, plaza walking alignments and individual tree locations. '+osm['timestamp']),
             *rs['sourceCredits'][:2],dict(name=CREDIT,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/',
                 notes='Original parametric models. Photographs used only as visual reference.')]
    save(REF/'footprint-inventory.json',dict(inventory,raster=rs['regions']['martin-place'],
         rasterMethod=rs['method'],scope='Named pedestrian precinct in Sydney LGA 17200. All source centroids in SA2 117031644 Sydney (North) - Millers Point. The detail rectangle is not a separate administrative unit.'))
    w,s,e,n=ground.bounds
    def route(name,a,b,alt=None,pitch=6):
        angle=math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
        def h(p):
            return alt if alt is not None else round(ground.sample(*p)+.33,3)
        return dict(name=name,lon=a[0],lat=a[1],altM=h(a),endLon=b[0],endLat=b[1],
                    endAltM=h(b),headingDeg=round(angle,2),pitchDeg=pitch)
    points=dict(overview=dict(name='俯瞰马丁广场步行街',lon=151.20624,lat=-33.86851,altM=367,
                              headingDeg=70,pitchDeg=-26,distanceM=457),
                walk=route('沿邮政总局拱廊向东步行',(151.2071202,-33.867476),(151.208368,-33.867588)),
                drive=route('沿皮特街向南',(151.208613,-33.866432),(151.208372,-33.868539)),
                drone=route('从钟楼向东飞越步行街',(151.207101,-33.867413),(151.212055,-33.867875),94,-12))
    config=dict(schemaVersion='theworld.region/v1',id=str(OUT),adcode='117031644',
                name='悉尼 · 马丁广场',nameEn='Sydney · Martin Place',
                description='从邮政总局的砂岩拱廊向东，穿过银行旧址、玻璃高楼和车站，抵达麦考利街。',
                origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=ground.bounds,
                coordinateSystem=rs['coordinateSystem'],license=LICENSE,attribution=credits,
                spawnPoints=points,waterLevelM=.03,minimumBuildingAreaM2=.1,
                cbdBoxes=[ground.bounds],scenicBoxes=[],lighting=dict(glassGain=.152,facadeGain=.66,roadGain=.28))
    save(OUT/'manifest.json',config)
    return [credits[0],credits[-1]]


def landmarks(ground,credits):
    with zipfile.ZipFile(ARCHIVE) as archive:
        features=json.loads(archive.read('martin-place/building.geojson'))['features']
    sites={f['properties']['osm_id']:shape(f['geometry']) for f in features}
    tall={int(v['uid'].split('/')[1]):v for v in load(RAW/'osm/tall.json')['buildings']}
    assert len(tall)==13 and set(tall)=={s[0] for s in SITES.values() if not s[7]}
    parts={f['properties']['uid']:shape(f['geometry']) for f in load(RAW/'osm/building-parts.geojson')['features']}
    photos=load(REF/'reviewed.json')['photos']
    promenade=read_plaza(ground.bounds)
    result=[]
    for fn,(oid,slug,zh,en,year,yaw,az,h,levels) in SITES.items():
        views,summary,cn,note,night,extra=NOTES[fn]
        geom=sites[oid]
        ids=[oid]
        if fn==geo.gpo:
            geom=geom.union(sites[448339172])
            ids.append(448339172)
        lon,lat=geom.centroid.coords[0]
        base=round(ground.sample(lon,lat),3)
        frame=LocalENU(lon,lat,base)
        extension={}
        refs=['https://www.openstreetmap.org/way/'+str(k) for k in ids]+extra
        if oid in tall:
            rec=tall[oid]
            h=rec['heightM']
            levels=rec['referenceFloors']
            extension['tallBuildingRank']=rec['rank']
            refs+=rec['references']
            if oid in PARTS:
                key='way/'+str(PARTS[oid])
                assert key in rec['parts']
                p=parts[key].centroid
                extension.update(towerPartId=key,focusLon=p.x,focusLat=p.y)
                refs.extend(['https://www.openstreetmap.org/'+k for k in rec['parts']])
        mat=geo.Palette()
        fn(mat)
        radius=max(math.hypot(*frame.to_xz(x,y)) for x,y in geom.convex_hull.exterior.coords)+4
        if fn in promenade:
            plot=promenade[fn]
            radius=max(radius,forecourt(mat,plot,frame,ground,yaw))
            refs.append('https://www.openstreetmap.org/way/'+str(plot['uid']))
            note+=f" Paved forecourt along way {plot['uid']}, {len(plot['trees'])} mapped trees. Walkway width, canopy dimensions and crown shapes are estimates."
        meshes=[m for m in vars(mat).values() if isinstance(m,MeshBuilder) and m.vertex_count]
        score=write_glb(OUT/'landmarks'/(slug+'.glb'),meshes,scene_name=slug)
        print(slug,score,flush=True)
        assert 25000<=score['triangles']<=160000 and score['primitives']<=16 and score['bytes']<8*1024**2
        entry=dict(id=slug,name=zh,nameEn=en,category='tower' if oid in tall else 'historic',file='landmarks/'+slug+'.glb',
                   lon=lon,lat=lat,baseAltM=base,yawDeg=yaw,scale=1,heightM=h,floors=levels,replacesOsmIds=ids,
                   extentRadiusM=math.ceil(radius),cutoutRadiusM=0,focusYawDeg=az,focusPitchDeg=17,
                   focusDistanceM=round(max(66,h*1.83),1),description=cn,descriptionEn=summary,
                   author=CREDIT,license='CC-BY-4.0',generator=SCRIPT,**extension)
        if fn==geo.gpo:entry.update(focusDistanceM=112,focusPitchDeg=29)
        if fn==geo.stephens:entry.update(focusDistanceM=57,focusPitchDeg=17)
        result.append(entry)
        audit=dict(officialName=en,yearBuilt=year,architecturalHeightM=h,floors=levels,
                   dimensionStatus='Council on Vertical Urbanism, architectural top and above-ground storeys.' if oid in tall else 'Historic sources and photographic estimates, see model assumptions.',
                   keyFeaturesVerified=[summary,cn],referenceSources=refs,
                   photoReferences=[dict(photos[v],referenceId=v) for v in views.split()],
                   nightLighting=dict(signature=night,status='Photometric values and switching schedules are simulated.',
                      supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   modelAssumptions=[note,'ENUs fitted to mapped footprints. Wall spacing, glazing tint, service equipment and hidden sides are visual approximations. Interiors and below-grade structures omitted.'])
        path=OUT/'building'/(slug+'.json')
        record=load(path) if path.exists() else {}
        record['architecturalAudit']=audit
        save(path,record)
    save(OUT/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=str(OUT),landmarks=result,attribution=credits))


def run(script,*args):
    subprocess.run([sys.executable,'pipeline/'+script+'.py','--region-dir',str(OUT),*map(str,args)],check=True)


def main():
    inventory=load(RAW/'osm/inventory.json')
    assert inventory['counts']['building']==81
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()==inventory['sha256']
    ground=RasterGrid(load(RAW/'raster/ground.json'))
    credits=configure(ground,inventory)
    landmarks(ground,credits)
    run('scout_building_references','--osm-zip',ARCHIVE)
    styles=load(REF/'style-overrides.json')
    overrides=styles['overrides']
    for key,patch in load(RAW/'osm/height-overrides.json')['overrides'].items():
        overrides.setdefault(key,{}).update(patch)
    for uid,height,code in [(245381523,82.7,13293),(299845167,85,19312)]:
        overrides.setdefault(str(uid),{}).update(heightM=height,heightSource=f'https://www.skyscrapercenter.com/building/id/{code}')
    # Foreground source heights also constrain the broad-scale LoD1 silhouettes.
    for rec in load(RAW/'osm/tall.json')['buildings']:
        uid=rec['uid'].split('/')[-1]
        overrides.setdefault(uid,{}).update(heightM=rec['heightM'],heightSource=rec['heightUrl'])
    for fn,(uid,slug,zh,en,year,yaw,az,h,levels) in SITES.items():
        if h:
            overrides.setdefault(str(uid),{}).update(heightM=h,heightSource='building/'+slug+'.json')
    # Represent the surrounding older commercial and public blocks in masonry.
    # Avoid visually unsupported residential balcony, tile-roof and industrial
    # profiles on untagged low buildings and on the telephone exchange.
    for rec in inventory['candidates']:
        uid=rec['uid'].split('/')[-1]
        tag=rec['tags']
        v=overrides.setdefault(uid,{})
        if uid in ('16749946','245381523','409035109','544415842','517778856','387746751','387746750','386563353','588857919','588857921','588857922') or not v:
            v.update(archetype='civic_arena_hub' if uid in ('16749946','517778856') else 'academic_campus',
                     facadeMaterial='mat_facade_office_stone',roofShape='flat',roofMaterial='mat_concrete_architectural',
                     rationale='Estimated neutral masonry street wall from the surrounding commercial and civic fabric, with a flat service roof.')
            if not tag.get('height') and not tag.get('building:levels') and rec['approximateAreaM2']<140:
                v.update(heightM=4.2,heightSource='Small ancillary structure, estimated at one level.')
    styles['summary']=dict(totalOverrides=len(overrides),
        byArchetype=dict(Counter(v['archetype'] for v in overrides.values() if 'archetype' in v)))
    save(REF/'style-overrides.json',styles)
    run('build_region','--osm-zip',ARCHIVE,'--dem-json',RAW/'raster/dem.json',
        '--ground-json',RAW/'raster/ground.json','--landcover-json',RAW/'raster/landcover.json')
    run('sync_building_provenance')
    run('export_engine_package')


if __name__=='__main__':
    main()
