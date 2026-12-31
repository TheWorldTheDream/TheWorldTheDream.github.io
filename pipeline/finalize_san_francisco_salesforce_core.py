#!/usr/bin/env python3
"""Source-backed core Transbay registry entries, architectural audits and config."""
import json
import math
import zipfile
from pathlib import Path
from urllib.parse import quote

from build_region import RasterGrid, LocalENU

REGION=Path('north-america/united-states/california/san-francisco/salesforce-transbay')
RAW=Path('raw-sources/san-francisco/salesforce-transbay')
REF=REGION/'building/references'
AUTHOR='TheWorld contributors (Codex)'
GENERATOR='pipeline/build_san_francisco_salesforce_core.py'
MODES=['daily','asian_games','golden_gala','cyber_pulse']

def read(path):return json.loads(path.read_text())
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')

sources=read(RAW/'osm/attribution.json')
dtm=RasterGrid(read(RAW/'raster/ground.json'))
attr=[{k:v for k,v in a.items() if k not in ('groups','queries')} for a in sources['sources']]
attr.extend([
    read(RAW/'raster/dem.json')['attribution'],
    read(RAW/'raster/landcover.json')['attribution'],
    {'name':'USGS 3DEP CA_SanFrancisco_1_B23 lidar point cloud','url':'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json','license':'Public Domain (USGS)','notes':'Classification 1, EPT levels 2–6. Independent observed vertical and horizontal building envelope samples; no point cloud or source imagery distributed.'},
    {'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Original geometry and materials. Reference photos support architectural facts; photo pixels are not distributed.'}])
license='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'
bounds=dtm.bounds
def route(name,a,b,alt,pitch):
    dlon=(b[0]-a[0])*math.cos(math.radians(a[1]));dlat=b[1]-a[1]
    aa,bb=(dtm.sample(*a)+.4,dtm.sample(*b)+.4) if alt is None else (alt,alt)
    return dict(name=name,lon=a[0],lat=a[1],altM=round(aa,3),headingDeg=round(math.degrees(math.atan2(dlon,dlat))%360,2),pitchDeg=pitch,endLon=b[0],endLat=b[1],endAltM=round(bb,3))
m={'schemaVersion':'theworld.region/v1','id':str(REGION),'adcode':'06075','name':'旧金山市 · Salesforce与Transbay金融区','nameEn':'San Francisco, California — Salesforce · Transbay','description':'旧金山金融区及Transbay城市核心，真实建筑平面、裸地高程、街道与滨湾摩天楼群，逐栋考证精模。','coordinateSystem':{'frame':'ENU-Y-UP','units':'meters','crs':'EPSG:4326','verticalDatum':'NAVD88 orthometric'},'origin':{'lon':round((bounds[0]+bounds[2])/2,7),'lat':round((bounds[1]+bounds[3])/2,7),'altM':0},'bounds':bounds,'license':license,'attribution':attr,'waterLevelM':.969,'minimumBuildingAreaM2':.1,'cbdBoxes':[bounds],'scenicBoxes':[],'lighting':{'glassGain':.14,'facadeGain':.66,'roadGain':.22}}
m['spawnPoints']={
 'overview':dict(name='Salesforce塔与Transbay天际线',lon=-122.3913,lat=37.7863,altM=330,headingDeg=303,pitchDeg=-15,distanceM=850),
 'drone':route('沿Howard Street低空穿越',(-122.39851,37.78658),(-122.39255,37.79126),94,-5),
 'drive':route('Mission Street · 金融区街道',(-122.39916,37.78853),(-122.39485,37.79194),None,2),
 'walk':route('Fremont Street · 交通中心下部',(-122.39670,37.79047),(-122.39518,37.78923),None,4)}
put(REGION/'manifest.json',m)
with zipfile.ZipFile(RAW/'osm/salesforce-transbay.zip') as z:
    fs=json.loads(z.read('salesforce-transbay/building.geojson'))['features']
fmap={str(f['properties'].get('osm_id')):f for f in fs}
entries=[]
for slug,oid,cn,en,cat,h,yaw,dist,pitch,desc,descen in [
    ('salesforce-tower',431972186,'Salesforce大厦','Salesforce Tower','tower',326.,-48,660,8,'旧金山最高楼，圆角收分玻璃幕墙、横向遮阳翼及45.7米高穿孔铝板灯光冠部。','Rounded, tapering curtain wall with continuous external sunshades and an illuminated perforated aluminium crown.'),
    ('181-fremont',445566153,'弗里蒙特街181号','181 Fremont','tower',246.9,-65,475,10,'56层斜切钢结构塔，高层住宅与下段办公由外露斜向巨型支撑和转换带衔接，西侧尖角冠部。','Faceted 56-storey mixed-use tower with exposed diagonal steel megabraces, transition truss and angular spired crown.'),
    ('salesforce-transit-center',542375290,'Salesforce交通中心与空中公园','Salesforce Transit Center & Park','civic',28.28,45,450,47,'五街区综合交通建筑，白铝穿孔波浪形外屏、底层通街门洞及5.4英亩空中花园。','Five-block transit complex with an elevated bus deck, curving perforated envelope and 5.4-acre roof park.')
]:
    f=fmap[str(oid)];a=f['properties'];lon=a['centroidLon'];lat=a['centroidLat']
    enu=LocalENU(lon,lat);coords=f['geometry']['coordinates'][0]
    if isinstance(coords[0][0],list):coords=coords[0]
    rad=math.ceil(max(math.hypot(*enu.to_xz(*c[:2])) for c in coords))+4
    # The transit terminal's source height describes its tallest roof features;
    # actual 70 ft garden deck with mature planting is kept below the approximate OSM total 30 m; registry records the generated 28.28m maximum.
    entries.append(dict(id=slug,name=cn,nameEn=en,category=cat,file=f'landmarks/{slug}.glb',lon=lon,lat=lat,baseAltM=round(dtm.sample(lon,lat),3),yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=[oid],heightM=h,extentRadiusM=rad,focusYawDeg=yaw,focusDistanceM=dist,focusPitchDeg=pitch,description=desc,descriptionEn=descen,author=AUTHOR,generator=GENERATOR,license='CC-BY-4.0'))

# Photo pixels were reviewed locally, and remain outside the region assets.
def commons(file,author,obs,view):
    return {'title':file.removesuffix('.jpg'),'artistHtml':author,'license':'CC BY-SA 4.0','descriptionUrl':'https://commons.wikimedia.org/wiki/File:'+quote(file.replace(' ','_')),'thumbUrl':'https://commons.wikimedia.org/wiki/Special:FilePath/'+quote(file.replace(' ','_')),'observation':obs,'cameraView':view,'cameraHeightAGLM':None,'discoveryMode':'visualReview'}
def official(title,author,page,img,obs,view):
    return dict(title=title,artistHtml=author,license='Reference-only; photographer rights retained, no image redistribution',descriptionUrl=page,thumbUrl=img,observation=obs,cameraView=view,cameraHeightAGLM=None,discoveryMode='visualReview')
P='https://pcparch.com/media/pages/work/'
S='https://pcparch.com/work/salesforce-tower'
T='https://pcparch.com/work/salesforce-transit-center'
F='https://www.arup.com/en-us/projects/181-fremont-tower/'
photos={
 'tower-roof':commons('Salesforce Tower Roof.jpg','InvadingInvader','实际冠顶为收分圆角方形外屏，内部有低于外缘的机械设备与屋顶平台；相邻空中公园和金融塔群为真实方位。','2022-08-30 DJI Mavic Air 2，文件标注37.789760,-122.396941。EXIF 377.7m above sea level；基准不详，不认定为≤100m AGL。'),
 'tower-park':commons('Salesforce Tower from Salesforce Park.jpg','Dead.rabbit','从公园仰拍看清弧形蓝灰玻璃、连续白银色水平遮阳翼以及垂直格栅，上端渐缩而冠部近乎平顶。','2021-04-04 空中公园37.788375,-122.397561 heading14.96°。公园70ft高于街面为建筑师公开数据，实际相机AGL未测。'),
 'skyline':commons('Salesforce Tower alongside 181 Fremont.jpg','Yair92002','2018年高处远摄显示Salesforce连续收分平滑冠与181 Fremont的晶体斜撑体量及湾桥，181仍有施工吊机因此未将施工设备作为常设结构。','2018-02-19 Twin Peaks 高位照片，实际相机AGL未公布。'),
 'tower-night':official('Salesforce Tower nighttime park','Jason O’Rear / Pelli Clarke & Partners',S,P+'salesforce-tower/5e0c6a52d1-1737998014/salesforce-tower-nighttime-park.jpg','高位夜照显示顶部发光帽、办公室零散暖白窗及沿空中公园走道的照明。光色分区原创重建。','高位暮夜，拍摄高度未公布。'),
 'fremont-park':commons('181 Fremont from Salesforce Park.jpg','Dead.rabbit','由空中公园仰拍的实际外立面呈灰银巨型斜撑、尖顶坡面、横向转换带与深蓝绿玻璃，结构连接侧面为三角形。','2021-04-04 公园37.788914,-122.396928 heading81.24°。相机实际AGL未测。'),
 'fremont-crown':official('181 Fremont Tower crown','Jay Paul Company / Arup',F,'https://www.arup.com/globalassets/images/projects/1/181-freemont-tower/181-freemont-tower-header.webp','湾桥前高位夜景显露西侧斜尖塔冠、斜向外露钢梁、亮白灯带及三角形玻璃冠部，对比立面转折。','高位冠部实景照，时间及AGL未公布。'),
 'fremont-side':official('181 Fremont architecture project','Heller Manus Architects / project photographer','https://www.hellermanus.com/181-fremont','https://www.hellermanus.com/181-fremont','项目照片中上段晶体冠部斜坡、斜向巨撑、横向三角带及分层玻璃外立面清晰。','高位专业建筑摄影实景，AGL未公布。'),
 'park-up':commons('Salesforce Park and bus bridge, seen from Salesforce Tower.jpg','Fullmetal2887','从塔楼向下看，公园实际长形草地、两侧曲线步行道、绿植及玻璃采光设施，屋面随街网延伸；交通匝道桥另属真实设施。','2018-08-17 Salesforce Tower 37.789836,-122.396881 heading212.15°，楼层和AGL未公布。'),
 'park-aerial':official('Salesforce Transit Center drone aerial','Jason O’Rear, Tim Griffith, Vittoria Zupicich / Pelli Clarke & Partners',T,P+'salesforce-transit-center/d64ad5617c-1737998025/salesforce-transit-center-drone-aerial.jpg','垂直俯拍清晰显示曲折双侧环道、椭圆玻璃采光顶、条形景观铺装、草坪与植物分区。','实际无人机高位俯拍，AGL未公开。'),
 'park-street':official('Salesforce Transit Center street level','Jason O’Rear, Tim Griffith, Vittoria Zupicich / Pelli Clarke & Partners',T,P+'salesforce-transit-center/3166d2beb4-1737998039/salesforce-transit-center-street-level-pedestrian.jpg','道路穿过底层而白色波曲孔板在高层跨街，首层有向外展开的斜撑混凝土柱。','街面实景，拍摄高度未公开。'),
 'park-screen':official('Salesforce Transit Center perforated aluminium screen','Jason O’Rear, Tim Griffith, Vittoria Zupicich / Pelli Clarke & Partners',T,P+'salesforce-transit-center/e0350a9cfa-1737998038/salesforce-transit-center-sir-roger-penrose2.jpg','白色不规则几何孔板形成近似织物的半透明立面屏，后方有钢结构与玻璃围护。孔板由原创建模的真实孔洞表示。','近地实景，拍摄高度未公开。'),
}
def pref(key):
    r=photos[key]
    return dict(author=r['artistHtml'],license=r['license'],url=r['descriptionUrl'],imageUrl=r['thumbUrl'],observation=r['observation'],cameraView=r['cameraView'],cameraHeightAGLM=r['cameraHeightAGLM'])
common=['Exact full OSM parent footprint, deterministic original geometry in ENU Y-up meters; reference photos support facts only. Shared PBR facades and individual physical relief.','Ground datum from USGS 1m NAVD88 bare-earth raster. Architectural dimensions have published or measured basis; detail spacing, fit, glazing reflectance and LED placement are exterior visual approximations.']
a={
 'salesforce-tower':dict(officialName='Salesforce Tower',architect='Pelli Clarke & Partners',architecturalHeightM=326.,floors=60,structuralSystem='Concrete core with perimeter frame and a tapering curtain wall, rounded corner glazing, external sunshades and perforated metal crown.',keyFeaturesVerified=['Architect project and press release document 1070 ft (326 m) and 60 floors, upper approximately 150 ft (45.72 m) perforated crown with 11,000 controllable LEDs.','USGS lidar Level 6 Class 1 returns support the full architectural top: NAVD88 p99.5 = 331.18m minus local ground 5.175m ≈ 326.0m. The shaft remains nearly constant until ~170m and then narrows.','2022 overhead photograph verifies the inset plant deck and rounded crown with mechanical roof equipment. Street and elevated photographs confirm white horizontal projecting bands, pale blue glass and upper narrowing.'],modelAssumptions=['The taper control points are fitted from 10m USGS lidar envelope sections; individual blades and metal ribs are geometric, not laser-surveyed shop drawings. Roof plant locations and LED point density are simplified from the visible roof. Original static light pattern does not replicate the commissioned animation.']+common,referenceSources=[S,'https://pcparch.com/news/salesforce-tower-celebrates-its-grand-opening','https://front.global/project/salesforce-tower-crown-illumination/','https://www.openstreetmap.org/way/431972186']),
 '181-fremont':dict(officialName='181 Fremont',architect='Heller Manus Architects; Arup structural engineer',architecturalHeightM=246.9,floors=56,structuralSystem='Shaped steel exoskeleton with diagonal megabraces, outrigger/transfer belt, tapered glazed faces and sloping roof lantern.',keyFeaturesVerified=['CVU records 246.9m architectural top, 250.1m physical tip including technical elements and occupied top 209.1m. Heller Manus records 802ft and Arup about 800ft; source measurement conventions differ. Model uses CVU architectural height, consistent with the lidar highest observation 254.15 NAVD88 minus 3.593m ground ≈ 250.56m total tip.','Heller Manus documents 56 floors, upper 17 floors as residences, 67 luxury units, lower offices and external megabraces.','Night close-up verifies triangular bright glazing, asymmetrical roof slope, long tapering western mast; external diagonal braces and upper horizontal transfer band are confirmed by park photo.'],modelAssumptions=['The upper crown and facade face offsets fit approximate lidar cross sections and professional photographs. The 3.2m technical antenna beyond architectural height is excluded; the structural upper mast remains. Actual OSM floor tag 57 and h244.4m are distinguishable from published CVU definitions.']+common,referenceSources=['https://www.hellermanus.com/181-fremont',F,'https://www.skyscrapercenter.com/building/181-fremont/664','https://www.openstreetmap.org/way/445566153']),
 'salesforce-transit-center':dict(officialName='Salesforce Transit Center & Park',architect='Pelli Clarke & Partners; PWP Landscape Architecture',architecturalHeightM=30.,floors=5,structuralSystem='Elevated steel-framed multimodal terminal with perforated aluminium wave facade, grade-level pedestrian and street passages, bus deck and landscaped roof.',keyFeaturesVerified=['Architect documents 5.4-acre roof park 70 ft (21.336m) above street level. Ground-level images confirm supported elevated screen over actual streets.','The actual OSM parent outline, level-3 roof path linework and mapped lawns/plazas, oculi and bridge lines provide the park layout. The actual 1st Street, Fremont Street and Beale Street road passages are open beneath the upper deck.','Official aerial verifies the meandering parallel perimeter paths, glass oculi and planted compartments. Elevated Commons photo independently confirms park layout.'],modelAssumptions=['The OSM total height tag is 30m (includes upper roof features; exact highest roof fixture not documented). Roof deck uses 21.336m, tree and skylight heights remain visual estimates. Original rhombus perforations reproduce screen transparency, without reproducing exact Penrose design. Vegetation and individual furniture are illustrative, actual roof paths are mapped.']+common,referenceSources=[T,'https://www.pwpla.com/projects/salesforce-park','https://www.openstreetmap.org/way/542375290','https://www.openstreetmap.org/way/616385872']),
}
keys={'salesforce-tower':['tower-roof','tower-park','skyline','tower-night'],'181-fremont':['fremont-park','fremont-crown','fremont-side','skyline'],'salesforce-transit-center':['park-up','park-aerial','park-street','park-screen']}
for slug,audit in a.items():
    audit['referenceSources'].append('https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json')
    audit['photoReferences']=[pref(key) for key in keys[slug]]
    audit['nightLighting']={'signature':'Original restrained window illumination and documented exterior crown, walkway and entrance luminaires.','supportedModes':MODES,'emissiveMaterials':['mat_glass_clear_structural','mat_led_accent_secondary','architectural_luminaire']}
    put(REGION/'building'/f'{slug}.json',{'architecturalAudit':audit})

# Keep one reviewed reference list for the core. Other agents contribute their
# own dossier sources; the final compiler assembles the complete registry.
put(REF/'core-reviewed.json',{'regionId':str(REGION),'references':list(photos.values())})
put(REF/'footprint-inventory.json',read(RAW/'osm/inventory.json'))
put(REF/'tall-inventory.json',read(RAW/'osm/tall.json'))
overrides=read(RAW/'osm/height-overrides.json')['overrides']
for entry in entries:
    overrides[str(entry['replacesOsmIds'][0])]=dict(heightM=entry['heightM'],heightSource='Architectural source and OSM; see LoD3 dossier',archetype='civic_arena_hub' if entry['category']=='civic' else 'modern_curtain_tower',facadeMaterial='mat_glass_curtain_sky',roofShape='flat')
overrides['542375290']['includeAboveGround']=True
overrides['542375290']['reference']='https://pcparch.com/work/salesforce-transit-center'
# OSM whole-building height is approximate, but this is a real aboveground
# terminal even though its source also tags the underground train level.
overrides['542375290']['heightM']=30.0
put(REF/'style-overrides.json',{'overrides':overrides})
tall={int(a['uid'].split('/')[-1]):a for a in read(RAW/'osm/tall.json')['buildings']}
for entry in entries:
    oid=entry['replacesOsmIds'][0]
    if oid in tall:entry['tallBuildingRank']=tall[oid]['rank']
put(RAW/'core-entries.json',{'landmarks':entries})
