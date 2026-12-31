#!/usr/bin/env python3
"""Build the Ciqikou manifest and reproducible architectural reference ledger."""
from __future__ import annotations
import json
import hashlib
from pathlib import Path
from urllib.parse import quote
from build_region import RasterGrid
from gltf_util import REPO_ROOT

REGION=REPO_ROOT/'asia/china/chongqing/chongqing/shapingba'
RAW=REPO_ROOT/'raw-sources/shapingba'
BOUNDS=[106.437,29.575,106.458,29.590]


def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')


def commons(title,author,license,observation,**metadata):
    filename=title.replace(' ','_'); h=hashlib.md5(filename.encode()).hexdigest(); q=quote(filename,safe='')
    return dict(title='File:'+title,discoveryMode='visualReview',artistHtml=author,license=license,
                descriptionUrl='https://commons.wikimedia.org/wiki/File:'+q,
                thumbUrl=f'https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/960px-{q}',
                observation=observation,cameraHeightAGLM=None,**metadata)


def external(title,author,source,observation,**metadata):
    return dict(title=title,artistHtml=author,license='Publicly viewable; rights retained by owner; reference only',source=source,observation=observation,cameraHeightAGLM=None,**metadata)


def main():
    dem=json.loads((RAW/'raster/dem.json').read_text()); lc=json.loads((RAW/'raster/landcover.json').read_text());g=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()))
    osm=dict(name='© OpenStreetMap contributors',license='ODbL-1.0',url='https://www.openstreetmap.org/copyright',source='https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf',sha256='8012be8e31196de1d11da5da7b683a288507549630c1144654b6ae8d5130cb30',notes='Geofabrik 2026-12-30T21:21:26Z, 磁器口建筑轮廓、地面道路、嘉陵江水域与中心线。')
    def spawn(name,lon,lat,alt,heading,pitch=0,**kw):
        return dict(name=name,lon=lon,lat=lat,altM=round(alt,3),headingDeg=heading,pitchDeg=pitch,**kw)
    spawns={
        'overview':spawn('嘉陵江西望磁器口古镇',106.453,29.5858,340,260,-22,distanceM=680),
        'drone':spawn('嘉陵江岸与古镇坡屋顶巡航',106.4488,29.5852,252,198,-13,endLon=106.448, endLat=29.5795,endAltM=255),
        'cruise':spawn('嘉陵江上眺望磁器口',106.4516226,29.5866977,168,220,7,endLon=106.4473,endLat=29.5897,endAltM=168),
        'rafting':spawn('沿嘉陵江向东南',106.4480877,29.5886755,168,120,0,endLon=106.4558336,endLat=29.5857388,endAltM=168),
        'drive':spawn('金碧街道路巡行',106.4424,29.5837624,g.sample(106.4424,29.5837624)+.3,185,0,endLon=106.4422,endLat=29.58035,endAltM=g.sample(106.4422,29.58035)+.3),
        'walk':spawn('磁器口古镇坡地步行',106.4479,29.58439,g.sample(106.4479,29.58439)+1.6,220,3,endLon=106.4482254,endLat=29.5814358,endAltM=g.sample(106.4482254,29.5814358)+1.6),
    }
    data=dict(schemaVersion='theworld.region/v1',id='asia/china/chongqing/chongqing/shapingba',adcode='500106',name='重庆市沙坪坝区（磁器口 · 嘉陵江岸）',nameEn='Shapingba, Chongqing (Ciqikou and Jialing Riverfront)',description='磁器口古镇山地、嘉陵江岸及重庆1949大剧院、宝轮寺大雄宝殿、重庆抗战教育博物馆三座独立 LoD3。',coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum='EGM2008 orthometric'),bounds=BOUNDS,origin=dict(lon=round((BOUNDS[0]+BOUNDS[2])/2,7),lat=round((BOUNDS[1]+BOUNDS[3])/2,7),altM=0.0),waterLevelM=168.0,spawnPoints=spawns,attribution=[osm,dem['attribution'],lc['attribution'],dict(name='TheWorld Contributors',license='CC-BY-4.0',notes='地标原创程序几何；照片观察及来源详见档案。')],lighting=dict(glassGain=.095,facadeGain=.7,roadGain=.18,waterGlintGain=.24),maxShipOffsetM=0.0)
    write(REGION/'manifest.json',data)
    photos={
        'baolun-front':commons('20250521 Baolun Si.jpg','Yumeto','CC BY-SA 4.0','寺院前广场正视大雄宝殿，青灰小瓦重檐、木柱斗拱、三门开敞、石台与七阶左右台阶；上层屋面飞檐及脊饰。',date='2025-05-21',cameraLocation=[106.447838,29.584421],viewpoint='ground-level courtyard',heightEvidence='Commons EXIF 显示海拔0米，与实测地势冲突；AGL未知。'),
        'ciqikou-roofs':commons('Ciqikou image 31.jpg','TarnishedPath','CC BY-SA 4.0','高位照片可见灰瓦连续双坡屋面、穿斗木架与白色填充、现代窗洞及背景高层。',date='2025-09-11',viewpoint='elevated street or platform',heightEvidence='拍摄高度、机型与地面高差均无明确证据。'),
        'ciqikou-street':commons('Street in the Old Town of Ciqikou.jpg','Willi Weasel','CC BY-SA 4.0','旧街双侧深灰瓦屋檐、木质门扇与栏杆、石板路、窄铺面与街巷高差。',date='2024-05-20',viewpoint='pedestrian street',heightEvidence='AGL未知。'),
        'ciqikou-station':commons('The Station Building of Ciqikou Station in Chongqing 2024.jpg','Kmchang28','CC BY-SA 4.0','高架地铁站房银灰金属曲面屋顶、分块灰石外墙与底层玻璃、站房楼梯。',date='2024-05-02',cameraLocation=[106.442619,29.580042],viewpoint='street level facing south',heightEvidence='AGL未知。'),
        'ciqikou-river':commons('重庆磁器口古镇远眺.jpg','Xiumuzidiao','CC BY 4.0','从江面回望岸线，近岸层级堤坎，与古镇建筑、现代道路高架及山体共同构成背景。',date='2024-05-02',viewpoint='river level',heightEvidence='AGL未知。'),
    }
    architecture='https://www.jianzhuyichan.com/Pages/ProjectDetails.aspx?id=605'; theatre='https://www.gooood.cn/chongqing-1949-grand-theatre-by-yueji-architectural-design-office.htm'; archdaily='https://www.archdaily.cn/cn/991404/zhong-qing-star-1949da-ju-yuan-zhong-qing-yue-ji-jian-zhu-she-ji-shi-wu-suo'; heritage='https://www.cqspb.gov.cn/bm/qwhlyw_64124/jczwgk_140517/ly/ggfw/lyml/202402/t20240218_12929357.html'; war='https://www.cqnews.net/1/detail/1286113481953042432/app/content_1286113481953042432.html'
    special={
        'theater-high':external('设计团队高位实景图册 006, 007, 013','PrismImage（谷德图册；建筑设计：悦集建筑设计事务所）',theatre,'高机位剧院平顶圆角椭圆形主厅、周边螺旋坡道与阶梯式广场；红色上部内环，灰白折翼屋面与深色顶环。',viewpoint='elevated aerial/terrace view, camera platform unspecified',heightEvidence='图册未给离地高度；不能认定低于100米。'),
        'theater-night':external('设计团队夜景图册 002, 018, 017, 029','PrismImage（谷德图册；建筑设计：悦集建筑设计事务所）',theatre,'暖白色 GRC 斜面、发暗红光的椭圆主厅幕墙、暖金色折翼木纹檐底和幕墙黑色结构件；下部入口满深玻璃。',viewpoint='ground or raised plaza',heightEvidence='AGL未知。'),
        'museum-front':external('四川省立教育学院旧址照片','李波主编《重庆抗战遗址遗迹图文集》，重庆大学出版社；华龙网刊载',war,'两层砖木混合主楼，灰砖或灰色墙面、纵向深色细格窗、墙体竖向窄凸带，双坡屋面及翘角、前方石台与雕饰栏杆、侧面下山阶梯。',viewpoint='lower terrace looking upward',heightEvidence='AGL未知；图文集照片无飞行元数据。'),
    }
    audits={
        'baolun-temple-main-hall':dict(officialName='宝轮寺大雄宝殿',architecturalHeightM=None,floors=1,structuralSystem='明代木构大殿，穿斗及斗拱，重檐屋顶，石台。',keyFeaturesVerified=['实景为深色五开间柱网、重檐飞翘、小青瓦、红褐色木门及中间开敞门洞。','2025 年地面照片可见大殿前台阶及青石广场。OSM 主殿独立轮廓，邻接药师殿保留低模。'],referenceSources=[architecture,heritage,'https://www.openstreetmap.org/way/1295736517',photos['baolun-front']['descriptionUrl']],photoReferences=[photos['baolun-front']],modelingNotes='屋面、柱距和高度依照片及 OSM 比例估算；主殿约12.35米，非测绘高度。暖色檐下微量灯源为夜间呈现估计，寺内真实灯具位置未验证。'),
        'chongqing-1949-theater':dict(officialName='重庆1949大剧院',architect='重庆悦集建筑设计事务所',architecturalHeightM=26,floors=None,structuralSystem='大型钢结构主厅；GRC人工凿面斜坡围护、双层GRG和夹胶玻璃、钛锌板折翼屋面。',keyFeaturesVerified=['设计单位说明主厅长80m、宽72m、高26m。','高位实况为圆角椭圆红色内环、浅石材外环斜坡围护与宽大公共台阶、玻璃入口和黑色折翼屋面。','夜景照红色顶环、檐底灯带及暖白浅石 GRC。'],referenceSources=[theatre,archdaily,'https://www.openstreetmap.org/way/1197396157','https://bbs.co188.com/thread-10198023-1-1.html'],photoReferences=[special['theater-high'],special['theater-night']],modelingNotes='采用 OSM 外轮廓、80×72×26m主厅尺寸和设计团队多张公开实拍建模；折翼、框架、阶梯的局部角度和面板分格按照片比例近似，旋转舞台及内部未制作。'),
        'war-education-museum':dict(officialName='四川省立教育学院旧址（重庆抗战教育博物馆）',architecturalHeightM=None,floors=2,structuralSystem='砖木结构混合式近代建筑，檐下撑拱，传统回纹脊饰。',keyFeaturesVerified=['原址保存两栋南北向砖木建筑，东栋432平方米、西栋390平方米。','照片显示馆楼两层、纵向细格玻璃窗、墙面分柱、坡屋顶飞翘角檐、横向石栏杆和侧向台阶。', '保留 OSM 1465788585 独立主馆轮廓，邻近校园建筑依 OSM 保留。'],referenceSources=[war,heritage,'https://www.openstreetmap.org/way/1465788585'],photoReferences=[special['museum-front']],modelingNotes='立面和台阶比例依据图文集照片推算，屋顶最高点约12米，非测绘尺寸；夜间入口照明是简化估计，无现场夜灯布局证据。其余旧校址建筑保留原轮廓 LoD2。'),
    }
    for slug,audit in audits.items():
        audit['materialIds']=['mat_stone_granite_plaza','mat_concrete_architectural','mat_roof_clay_tile_jiangnan','mat_glass_clear_structural'] if slug!='chongqing-1949-theater' else ['mat_stone_granite_plaza','mat_concrete_architectural','mat_glass_clear_structural','mat_metal_anodized_silver']
        audit['nightLighting']=dict(signature='暖色檐下照明' if slug!='chongqing-1949-theater' else '红色内环、暖色折翼檐底及入口',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],materials=['ciqikou_warm_luminaire']+(['theater_red_luminaire'] if slug=='chongqing-1949-theater' else []),evidence='夜间灯位参考剧院设计图册' if slug=='chongqing-1949-theater' else '未取得特定夜间照明图，采用少量暖色低亮度灯源推断')
        write(REGION/'building'/f'{slug}.json',dict(architecturalAudit=audit))
    reviewed=dict(usage='开放许可照片及公开可访问的建筑图册仅用于事实与造型观察；原照片不嵌入资产或分发。高位图均不具备可证明≤100m AGL的元数据。',photos=photos,externalReferencePhotos=special,landmarkViews={'baolun-temple-main-hall':['baolun-front']},landmarkExternalViews={'chongqing-1949-theater':['theater-high','theater-night'],'war-education-museum':['museum-front']},overrides={})
    reviewed['overrides']['1295736518']=dict(archetype='jiangnan_heritage',facadeMaterial='mat_facade_jiangnan_whitewall',roofMaterial='mat_roof_clay_tile_jiangnan',roofShape='pitched',reference='baolun-front',heightM=8.5,heightSource='Adjacent temple hall; architectural typology estimate rather than measured height',rationale='相邻寺院药师殿使用同片传统屋面及木构风格；并非独立照片观察。')
    reviewed['overrides']['1295736517']=dict(archetype='jiangnan_heritage',facadeMaterial='mat_facade_jiangnan_whitewall',roofMaterial='mat_roof_clay_tile_jiangnan',roofShape='pitched',reference='baolun-front',heightM=12.35,heightSource='Approximate photo proportion of main hall')
    reviewed['overrides']['584308338']=dict(archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofMaterial='mat_metal_anodized_silver',roofShape='low_gable_metal',reference='ciqikou-station',heightM=18,heightSource='Station exterior photo proportional estimate')
    for key,photo in [('theater-reference',special['theater-high']),('museum-reference',special['museum-front'])]:reviewed['photos'][key]=photo
    reviewed['overrides']['1197396157']=dict(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat',reference='theater-reference',heightM=26,heightSource='Architectural design team: main hall height 26 m')
    reviewed['overrides']['1465788585']=dict(archetype='academic_campus',facadeMaterial='mat_facade_brick_academic',roofMaterial='mat_roof_clay_tile_jiangnan',roofShape='pitched',reference='museum-reference',heightM=13.71,heightSource='Photo proportions and slope estimate; height unmeasured')
    reviewed['photos']['renshou-heritage-record']=dict(title='仁寿桥历史构造信息',source='https://www.sohu.com/a/272669327_563335',observation='清宣统二年建单拱石桥，桥长36米，宽4米、拱跨5米。位置由文物名录与OSM确定。文字参考，非独立实景图像。')
    reviewed['overrides']['1465788586']=dict(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat',reference='renshou-heritage-record',heightM=3.4,heightSource='Low massing estimate for documented stone arch bridge')
    write(REGION/'building/references/reviewed.json',reviewed)

if __name__=='__main__':main()
