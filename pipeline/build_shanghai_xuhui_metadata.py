#!/usr/bin/env python3
"""Create Xuhui West Bund metadata and photo-review inputs. No photos are shipped."""
import hashlib,json,urllib.parse,sys
from pathlib import Path
from build_region import RasterGrid
ROOT=Path(__file__).resolve().parent.parent
REGION='asia/china/shanghai/shanghai/xuhui'
P=ROOT/REGION
R=ROOT/'raw-sources/xuhui'
BOUNDS=[121.452,31.164,121.471,31.188]
GROUND=RasterGrid(json.loads((R/'raster/ground.json').read_text()))
DEM=json.loads((R/'raster/dem.json').read_text())['attribution']
COVER=json.loads((R/'raster/landcover.json').read_text())['attribution']
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def alt(lon,lat):return round(GROUND.sample(lon,lat)+.055,2)
def spawn(name,lon,lat,height,heading,pitch,**extra):
    return dict(name=name,lon=lon,lat=lat,altM=height,headingDeg=heading,pitchDeg=pitch,**extra)

# OSM gives the named site but no facade. Use known business function
# for the ninth archetype; label this inference separately from photo reviews.
if "--styles" in sys.argv:
    f=P/'building/references/style-overrides.json'
    j=json.loads(f.read_text())
    entry=j['overrides'].get('1446460218')
    if entry is None:
        raise ValueError("Canxing Building missing from district scout output")
    entry.update(archetype='tech_headquarters',facadeMaterial='mat_glass_curtain_charcoal',
                 roofMaterial='mat_concrete_architectural',roofShape='stepped_parapet',
                 rationale='传媒办公及科技企业办公综合体，按用途归入总部科技办公类型；深色玻璃及屋面为类型推断，不声称逐栋照片核对。',
                 inferenceSource='https://www.canxingdasha.cn/blog/1.html')
    counts={}
    for item in j['overrides'].values():
        a=item['archetype']
        counts[a]=counts.get(a,0)+1
    j['summary']['byArchetype']=counts
    write(f,j)
    sys.exit(0)

OSM=dict(name='© OpenStreetMap contributors',license='ODbL-1.0',url='https://www.openstreetmap.org/copyright',
         source='https://download.geofabrik.de/asia/china/shanghai/shanghai-261230.osm.pbf',
         sha256='e5c0866591d107b3bfdf1f715cb6f7e56296a475a469b834c5cd6acc40701b2b',
         notes='Geofabrik Shanghai, 2026-12-30T21:21:26Z. Derived geographic database under ODbL 1.0. Full continuous rectangular extract including river banks; no downsampling of valid building footprints.')
OWN=dict(name='TheWorld Contributors',license='CC-BY-4.0',url='https://github.com/TheWorldTheDream/TheWorldTheDream.github.io',
         notes='Original geometry, parameterized architectural modeling and evidence from referenced photos (no photo texture redistribution).')
manifest=dict(schemaVersion='theworld.region/v1',id=REGION,adcode='310104',name='上海市徐汇区（徐汇滨江 · 西岸美术馆大道）',nameEn='Xuhui District, Shanghai (West Bund Art Corridor)',
              description='沿黄浦江走过工业遗存改造的当代美术馆，从龙美术馆、龙腾大道至西岸美术馆与油罐艺术中心。',
              origin=dict(lon=121.4615,lat=31.176,altM=0),bounds=BOUNDS,waterLevelM=0,maxShipOffsetM=35,
              attribution=[OSM,DEM,COVER,OWN],lighting=dict(glassGain=.095,facadeGain=.52,roadGain=.16),
              spawnPoints={
                  'overview':spawn('黄浦江上空 · 油罐艺术中心与西岸美术馆',121.4636,31.1678,125,272,-11,distanceM=460),
                  'drone':spawn('西岸美术馆和油罐艺术中心上空',121.461,31.1655,54,315,-10,endLon=121.4613,endLat=31.1702,endAltM=84),
                  'drive':spawn('龙腾大道 · 滨江向北',121.4583131,31.1727988,alt(121.4583131,31.1727988)+.35,341,-3,endLon=121.4578098,endLat=31.1741741,endAltM=alt(121.4578098,31.1741741)+.35),
                  'walk':spawn('龙腾大道 · 从油罐艺术中心往西岸美术馆',121.458205,31.16745,alt(121.458205,31.16745)+.26,8,4,endLon=121.45828,endLat=31.16825,endAltM=alt(121.45828,31.16825)+.26),
                  'cruise':spawn('黄浦江 · 西岸艺术之旅',121.4632,31.1696,0,274,6,endLon=121.4622,endLat=31.1718,endAltM=0),
                  'rafting':spawn('黄浦江 · 沿西岸顺流',121.461,31.1791,0,7,3,endLon=121.46116,endLat=31.1825,endAltM=0),
              })
if not (P/'manifest.json').exists():
    write(P/'manifest.json',manifest)
else:
    d=json.loads((P/'manifest.json').read_text());d.update(manifest);write(P/'manifest.json',d)

def photo(title,author,lic,obs):
    fn=title.replace(' ','_')
    h=hashlib.md5(fn.encode()).hexdigest()
    n=urllib.parse.quote(fn)
    return dict(title='File:'+title,discoveryMode='visualReview',artistHtml=author,license=lic,descriptionUrl='https://commons.wikimedia.org/wiki/File:'+n,
                thumbUrl=f'https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{n}/960px-{n}',observation=obs)
photos={
 'long1':photo('20251129 Long Museum West Bund (II).jpg','Supanut Arunoprayote','CC BY 4.0','广场正面看见成对向内出挑的清水混凝土半拱、灰色竖向金属屏风及中央老煤料斗梁柱。'),
 'long2':photo('20251129 Long Museum West Bund.jpg','Supanut Arunoprayote','CC BY 4.0','水平屋面、圆弧形悬挑下弦和室外贯通的煤漏斗廊；广场地面保留两列铁轨痕迹。'),
 'west1':photo('Appearance of west bund museum shanghai, June 2020.jpg','Lcsun','CC BY-SA 4.0','有细银色竖梃与横缝的浅乳白玻璃面板，大块蓝灰通透端窗，广场为灰色铺装及方形树池。'),
 'west2':photo('Ladder of West Bund Museum Shanghai, Jun 2020.jpg','Lcsun','CC BY-SA 4.0','宽大露天灰石阶梯通往较低入口檐顶的层面，阶梯扶手与矮墙为独立构件。'),
 'tank1':photo('Appearance of Tank Shanghai,Jul 2020.jpg','Lcsun','CC BY-SA 4.0','白色罐体旁为下沉广场的长条玻璃门厅，矩形钢结构展厅出挑形成带窗洞的盒状体。'),
 'tank2':photo('Tank Shanghai 20210209 02.jpg','Tigerzeng','CC BY-SA 4.0','白灰涂装工业圆罐，环状焊缝、黑色细护栏、圆形和长圆形小窗及白色圆管入口。'),
 'tankplan':photo('Floor Plan of Tank Shanghai.jpg','Lcsun','CC BY-SA 4.0','现场导览牌示意五个罐的位置及入口、相邻展廊连接形式，佐证第2罐相对方位，并与 OSM 匿名圆形轮廓核对。'),
 'river':photo('Xuhui Riverside Shanghai.jpg','Livelikerw','CC BY-SA 3.0','2014 年历史滨江视角，岸边公寓多为浅灰米色带水平阳台和小型冠部，远景为玻璃高楼。只作为风貌线索，不推定当前各楼外立面。'),
}
views={'long-museum-west-bund':['long1','long2'],'west-bund-museum':['west1','west2'],'tank-shanghai':['tank1','tank2','tankplan']}
lms=[
 dict(id='long-museum-west-bund',name='龙美术馆（西岸馆）',nameEn='Long Museum West Bund',lon=121.460216,lat=31.1859154,heightM=12.8,replacesOsmIds=[9653742],cutoutRadiusM=0,arch='柳亦春 / 大舍建筑设计事务所（Atelier Deshaus）',floors=2,
      description='旧北票码头煤漏斗廊夹在钢筋混凝土伞拱展厅之间，东西轴向贯通，留出开放庭院。',
      features=['地上两层，清水混凝土墙与可向两侧挑出的曲线伞拱构成独立空间。','保留原码头约 110×10×8m 的煤料斗卸载桥；伞拱与旧工业梁柱对照。','西北广场可见灰色垂直筛网金属面板、老桥梁柱与铺装轨道痕迹。'],
      structure='现浇清水混凝土独立墙式悬臂伞拱与旧煤料斗槽桥，利用原地下结构。',sources=['https://www.westbund.com/cn/index/Visitors_guide/Location/Long-Museum-West-Bund.html','https://www.archdaily.com/zh/778009/long-mei-zhu-guan-xi-an-guan-da-she-jian-zhu','https://jzgc.cug.edu.cn/__local/9/14/2E/FDBBB677DBD92B4A6B0B604636C_4891D1AE_4ED073.pdf?e=.pdf','https://www.openstreetmap.org/relation/9653742'],
      assumptions='12.8m 高伞拱作为主要体量模型高度；跨度、屏风、庭院小品与局部屋面细节为照片及 OSM 形态辅助近似，未复建完整地下展厅。照明为檐下暖光与地面引导灯的场景估计，并非实际灯位测绘。'),
 dict(id='west-bund-museum',name='西岸美术馆',nameEn='West Bund Museum',lon=121.4593046,lat=31.1695533,heightM=17,replacesOsmIds=[745277168],cutoutRadiusM=0,arch='David Chipperfield Architects',floors=2,
      description='三个风车状排布的 17 米高乳白玻璃展厅围绕双层通高门厅，广场台阶及外挑檐顶面向黄浦江。',
      features=['三个主要展厅体量高 17m，围绕中间双层通高门厅呈风车状布置。','乳白色半透明回收玻璃外墙具有银色横竖框，外端有通透大窗；入口檐盖低于展厅屋顶。','江边有抬高的公共滨水平台与宽阶梯。'],
      structure='独立展厅结构围合低层入口与门厅，三座半透明玻璃展盒和外挑门厅雨棚。',sources=['https://davidchipperfield.com/projects/west-bund-museum','https://www.shanghai.gov.cn/hsxzxqye/index.html?id=4105329','https://www.openstreetmap.org/way/745277168'],
      assumptions='风车状体量依 OSM 外轮廓与公开建筑资料近似分解，阶梯、外部雨篷、玻璃分格及铺装为照片估算。无地下层与展品。灯光取自建筑师所述夜间棱彩玻璃与照片可见入口形态，未重现实测配光。'),
 dict(id='tank-shanghai',name='上海油罐艺术中心',nameEn='TANK Shanghai',lon=121.45935,lat=31.16665,heightM=17.54,replacesOsmIds=[725029867,725029868,725029869,725029870,725029871,745536118,745536121,863990763,1271909272],cutoutRadiusM=0,arch='OPEN 建筑事务所 / 李虎、黄文菁',floors=3,
      description='五座原龙华机场航油罐由覆土超级地面串联，白色焊接圆罐间穿插玻璃展廊和室外舞台。',
      features=['原五个航油罐再利用，Z 形覆土超级地面下串联多功能大厅。','2号罐有开放圆形庭院及屋顶平台，3号罐保留凸穹顶和天窗，5号罐被长方展厅穿越形成两端室外舞台。','白色旧罐的水平焊缝、深色圆窗、屋顶细护栏和下沉广场玻璃门厅可见。'],
      structure='保留旧航油罐钢壳、加入独立钢结构与混凝土公共连接地景。',sources=['https://openarch.com/task/123','https://openarch.com/cn/task/123','https://www.openarch.com/sites/default/files/pdf/2019-08/2019_07_TA.pdf','https://www.xuhui.gov.cn/gzfw-shdt/20260924/576658.html','https://www.openstreetmap.org/way/745536121'],
      assumptions='五座独立圆形由 OSM 量测其直径约23及28m，含匿名轮廓 725029871 所示第2罐。12.8–17.54m 为照片比例估计的模型高，未取得实测。3层仅表示公开资料所述4号罐上部展览空间，其他罐层数不一。实际节庆可将工业罐作投影屏，场景采用原创建筑泛光及入口灯，未复制任何投影作品。')
]
regs=[]
for l in lms:
    d={k:l[k] for k in ('id','name','nameEn','lon','lat','heightM','replacesOsmIds','cutoutRadiusM','description')}
    d.update(file=f"landmarks/{l['id']}.glb",category='civic',baseAltM=alt(l['lon'],l['lat']),scale=1,yawDeg=0,license='CC-BY-4.0',author='TheWorld Contributors (Codex)',generator='pipeline/build_shanghai_xuhui_landmarks.py')
    d['focusYawDeg'],d['focusDistanceM']={'long-museum-west-bund':(-112,160),'west-bund-museum':(110,180),'tank-shanghai':(85,260)}[l['id']]
    regs.append(d)
    audit=dict(officialName=l['name'],officialNameEn=l['nameEn'],architect=l['arch'],architecturalHeightM=l['heightM'],floors=l['floors'],structuralSystem=l['structure'],
        heightNote='油罐各罐高度为照片比例估计，登记值对应模型最大高度。' if l['id']=='tank-shanghai' else '公开建筑设计数据。',
        keyFeaturesVerified=l['features'],nightLighting=dict(signature={
            'long-museum-west-bund':'伞拱檐下的暖光与低位引导灯为场景近似，依据外观确认其布置范围。',
            'west-bund-museum':'建筑师描述夜间透光玻璃呈棱彩，模型以入口玻璃及立面下沿、檐底的独立发光几何表现。',
            'tank-shanghai':'实际光影节以油罐作大型投影面；模型呈现门廊及罐周的暖色自发光灯带和玻璃内透光，保留工业罐的浅色表面。'}[l['id']],
        supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','mat_led_accent_primary','mat_led_accent_secondary']),modelScope=l['assumptions'],referenceSources=l['sources'],
        photoReferences=[dict(url=photos[v]['descriptionUrl'],credit=photos[v]['artistHtml']+', '+photos[v]['license'],observation=photos[v]['observation']) for v in views[l['id']]])
    f=P/'building'/f"{l['id']}.json"
    if f.exists(): previous=json.loads(f.read_text())
    else: previous={}
    previous['architecturalAudit']=audit
    write(f,previous)
write(P/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=REGION,landmarks=regs,attribution=[OSM,OWN]))
review=dict(usage='开放照片视觉比对，仅保留事实观察与出处；建模不嵌入影像。',photos=photos,landmarkViews=views,
    overrides={
        '9653742':dict(reference='long1',archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='curved_canopy'),
        '745277168':dict(reference='west1',archetype='civic_arena_hub',facadeMaterial='mat_glass_curtain_sky',roofMaterial='mat_concrete_architectural',roofShape='flat'),
        '725029867':dict(reference='tank1',archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofMaterial='mat_metal_anodized_silver',roofShape='dome'),
        '725029868':dict(reference='tank1',archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofMaterial='mat_metal_anodized_silver',roofShape='dome'),
        '725029869':dict(reference='tank2',archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofMaterial='mat_metal_anodized_silver',roofShape='dome'),
        '725029870':dict(reference='tank2',archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofMaterial='mat_metal_anodized_silver',roofShape='dome'),
    })
write(P/'building/references/reviewed.json',review)
