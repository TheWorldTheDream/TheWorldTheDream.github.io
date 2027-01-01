#!/usr/bin/env python3
"""Auditable metadata and non-conflicting registry patch for Xiaoshan commercial towers."""
import hashlib
import json
import struct
from pathlib import Path
from build_xiaoshan_reviewed_commercial import REGION,RAW,PHOTOS,CONFIG,GEN

def read(path):return json.loads(path.read_text())
def put(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')

COMMONS=read(PHOTOS/'commons.json')
MORE=read(PHOTOS/'more.json')
EXTRA=read(PHOTOS/'extra.json')
PATCH=read(PHOTOS/'registry-geometry-patch.json')
SOURCE_IDS={slug:ids for slug,(ids,_,_) in CONFIG.items()}
UNKNOWN='待核验：网页未给出照片拍摄日期，不能以网页发布时间或图片上传路径替代实拍日期。'
HEIGHT_UNKNOWN='相机拍摄高度未公布，未证实≤100m AGL。'
PRIVATE='仅视觉资料参考；摄影者权利保留，图片未随资产重新发布。'

def photo(page,image,author,capture,date_evidence,view,obs,license=PRIVATE):
    return dict(descriptionUrl=page,url=page,imageUrl=image,author=author,license=license,
                captureDate=capture,dateEvidence=date_evidence,cameraHeightAGLM=None,
                viewHeightEvidence=view,observation=obs)

def common(key,author,lic,capture,view,obs):
    r=COMMONS[key]
    return photo(r['url'],r['imageUrl'],author,capture,'Wikimedia Commons 文件页作者注明的实际拍摄日期，而非上传日期。',view,obs,lic)

def image_ref(database,key,author,capture,date_evidence,view,obs):
    r=database[key]
    return photo(r['page'],r['url'],author,capture,date_evidence,view,obs)

def park(key,obs):
    return image_ref(MORE,key,'潮新闻 / 钱江世纪城现场报道图片','2025-09',
        '2025-09-30潮新闻当日报道H07公园近期完成改造并首次亮相。选取文中明确标记“改造后”的现场画面，可据同期报道定位2025年9月；确切拍摄日未公布。',
        '地面实景或高位视角。'+HEIGHT_UNKNOWN,obs)

def historical(key,author,lic,capture,obs):
    return common(key,author,lic,capture,'街道视角，'+HEIGHT_UNKNOWN,obs)

def project_photo(db,key,author,view,obs):
    return image_ref(db,key,author,None,UNKNOWN,view,obs)

WANG_OLD=historical('wang-old','Huandy618','CC0 1.0','2024-05-26','望朝塔的两次连续渐变八角截面、成对浅色斜巨柱与水平镶玻璃带。')
BODI_OLD=[
    historical('bodi-old','Huandy618','CC0 1.0','2024-05-26','博地C及两低塔的圆润三角截面、弧形顶屏和深青蓝纯净玻璃。'),
    historical('bodi-old2','Huandy618','CC0 1.0','2024-05-26','独立三塔高低、上部实景回收与银色边带，最矮两塔没有虚构塔尖。'),
]
HOTEL_OLD=[
    historical('hotel-old','Huandy618','CC BY-SA 4.0','2014-12-08','石材格框塔身、顶部阶梯式金色金字塔形屋冠。'),
    historical('hotel-old2','Huandy618','CC BY-SA 4.0','2014-12-08','与街道相邻的独立高塔及宽低裙房，屋冠非偏置桅杆。'),
]
PANO=common('pano','Liuxingy','CC BY-SA 4.0','2025-09-22','钱塘江隔岸城市全景，实际拍摄高度未公布。',
            '环形泳馆后方真实两座深玻璃润奥商务中心塔楼，高低错落、近江低塔与远江高塔；实际城市天际线中塔冠呈平顶。')
RIVER=common('river','Takashishin','CC BY-SA 4.0','2025-12-27',
             'Wikimedia 文件注明拍摄点30.243753,120.212181，朝向108.66°，跨江地面/栏岸视角，实际相机高度未公布。',
             '杭州之门左侧、白色游泳馆后可见润奥高低塔，平顶与纵向银框清晰，且没有中上层横跨双塔桥。')

DETAILS={
'wangchao-center':dict(name='望朝中心 · 极氪总部（280m）',en='Wangchao Center · ZEEKR Headquarters (280m)',architect='Skidmore, Owings & Merrill (SOM)',floors=57,height=280.,structure='核心筒、八根斜向曲线巨柱及钢楼层体系；八角形剖面随高度连续收分、扩展。',
  summary='连续两段波浪曲面、八根白色斜巨柱、层间银线和顶部平直会所层，另有十层配套楼。',summaryEn='Two continuously undulating volumes, eight inclined silver megacolumns, flat upper club level and separate ten-storey annex.',
  recent=True,photos=[park('park-3','改造后图明确可见望朝中心近地段连续弯曲八根浅色巨柱和深蓝玻璃幕墙，与SOM真实外观对应。')],
  historic=[WANG_OLD,project_photo(MORE,'wang26-1','Hanbean Photography / 北风窗 4月11日2026转载','高位斜俯视，'+HEIGHT_UNKNOWN,'日景整座塔楼曲面截面、白色巨柱和陪衬十层配套楼。2026年4月11日报道发布，但确切拍摄时间未公布。'),project_photo(MORE,'wang26-4','Hanbean Photography / 北风窗','高位夜景，'+HEIGHT_UNKNOWN,'实景夜间内透灯光沿巨柱围合的变化曲面分布。')],
  refs=['https://www.som.com/projects/one-century/','https://www.skyscrapercenter.com/building/hangzhou-wangchao-center/32891','https://www.gooood.cn/hangzhou-wangchao-center-china-by-som.htm','https://hao.cnyes.com/post/241941'],
  note='SOM、CVU独立确认建筑高度280m，SOM项目资料57层、CVU54个主层，2026媒体288m口径不同。用同口径280m和SOM57层数。真实建筑没有虚构八角晶钻尖塔；建筑轮廓从公开立面图和目视照片推估，精确曲线截面和玻璃模块尺寸未实测。2025年9月实景图确认下部特征，2026年发布的高位全塔照拍摄日未知，后者只作补充参考。'),
'boya-times-center':dict(name='博亚时代中心（223m）',en='Boya Times Center (223m)',architect='美国Gresham Smith（公开项目介绍）；CVU未独立确认设计方',floors=50,height=223.,structure='办公超高层框架与蓝银玻璃幕墙，顶部浅色外框在上段收拢。',
  summary='50层蓝银玻璃办公塔，立面真实连续横窗、双侧浅白长框和顶部弧线收拢，低层配套楼。',summaryEn='Fifty-storey blue-silver office shaft with actual continuous glazing and pale inset crest frame, plus mapped lower annex.',
  recent=False,photos=[project_photo(EXTRA,'boya2026-0','房天下项目外景图','地面仰拍，'+HEIGHT_UNKNOWN,'蓝银玻璃连续大面，顶部银白弧线围合，非旧模型金色镂空门。图片路径2024-08-15，2026房源网页仍引用旧图。')],
  historic=[],refs=['https://www.skyscrapercenter.com/building/boya-times-center/42533','https://zh.wikipedia.org/wiki/博亚时代中心','https://m.fang.com/zf/hz/3_511472386.html','https://tidenews.com.cn/news.html?id=3264067'],
  note='CVU确认223m/50层2023年竣工，原OSM高度222m仅相差1m。2026出租网页外景图片的服务器路径是2024-08-15，不足以确认2025后实拍。2025 H07公园报道确认该楼仍在，但画面中该高塔完整轮廓辨识不足。本模型修正明显的旧造型、颜色和朝向错误，当前实景审核未通过。'),
'nuode-wealth-center':dict(name='诺德财富中心双塔（约155/110m，估算）',en='Nuode Wealth Center — twin towers (estimated 155/110m)',architect='未独立确认',floors=37,height=155.,structure='真实相邻高低玻璃幕墙双塔，银色层带与圆润波浪状边缘。',
  summary='两座真实轮廓定位的蓝玻双塔，圆润轮廓、连续弧形横带及地面商业配套。',summaryEn='Two independently positioned mapped blue-glass towers with softly curved floor edges, silver horizontal bands and low lobby.',
  recent=False,photos=[project_photo(MORE,'nuode-0','诺德财富中心办公租赁网页图','地面街道视角，'+HEIGHT_UNKNOWN,'现有两塔蓝色玻璃、层层银色弧形带、低部石材窗墙，无高空跨塔连廊证据。'),project_photo(MORE,'nuode-1','诺德财富中心办公租赁网页图','入口地面视角，'+HEIGHT_UNKNOWN,'真实矩形大堂和低部玻璃雨棚。')],
  historic=[],refs=['https://www.nuodecaifu.cn/index.html','https://www.zhink.cc/index/industry_brand/project/cat_id/18.html','https://www.goger.net/projects/nord-fortune-center-phase-1','https://fdc.fang.com/news/2021-04-19/39401938.htm','https://www.taogongwei.com/building/detail/2351','https://tidenews.com.cn/news.html?id=3264067'],
  note='运营商高格、安居客、淘工位和独立2021房天下市场报告相互支持主楼37层、标准层3.9m、入口13.5m。主楼以36×3.9+13.5≈153.9m并考虑未测顶屏，采用约155m估算。副塔约110m沿用原OSM两楼150/210相对比例及实照明显较低的体量，25层为拟合估算，均未经独立量测。原OSM绝对210/150m与楼层资料冲突，不当作已验证实高。照片确认蓝玻与曲线层带，去掉无依据的空中高连廊、停机坪和塔尖；低层连接部分基于独立GIS轮廓。近期照片未确认拍摄时间。'),
'bodi-center':dict(name='博地中心东南侧150.2m塔楼（A/B）',en='Bodi Center Southeast Tower (A/B, 150.2m)',architect='Woods Bagot',floors=33,height=150.2,structure='真实三角圆角塔楼与纯净玻璃幕墙。',
  summary='博地中心独立东南副塔，圆润三角平面、连续蓝绿玻璃和收分顶屏。',summaryEn='Independent southeast Bodi tower, rounded triangular plate, uninterrupted blue-green glazing and curved roof screen.',
  recent=True,photos=[park('park-3','改造后照片上半部分显示博地两塔下部蓝青色玻璃立面、浅色竖向边框和连接地面商业裙房。')],historic=BODI_OLD,
  refs=['https://woodsbagot.shallpay.cn/zh-cn/projects/hangzhou-bodi-centre/','https://www.bodichina.com.cn/集团产品/博地中心丽筠酒店/','https://www.skyscrapercenter.com/building/bodi-center-tower-a/15879','https://www.skyscrapercenter.com/building/bodi-center-tower-b/15878'],
  note='CVU确认A、B均150.2m（34/33层），旧OSM180m标称高估。A/B字母与这两块原始OSM轮廓的对应未独立确认，用东南侧、西北侧来区别两座真实分体塔；按西北34/东南33层暂分配给两塔，保留其独立坐标和同一经证实高度。近期照片确认实际地面外观，完整屋冠参考2024近景。'),
'hz-tall-xiaoshan-018-604681797':dict(name='博地中心西北侧150.2m塔楼（A/B）',en='Bodi Center Northwest Tower (A/B, 150.2m)',architect='Woods Bagot',floors=34,height=150.2,structure='真实三角圆角塔楼与纯净玻璃幕墙。',
  summary='博地中心独立西北副塔，圆润三角平面、真实与东南塔间距、浅银竖带及平滑顶部。',summaryEn='Independent northwest Bodi tower, rounded triangular plate, accurate mapped spacing, pale edge ribs and soft crest.',
  recent=True,photos=[park('park-3','2025年9月改造后的实际街景中可见两个低楼通过下部玻璃裙房连接，独立地面塔体可辨。')],historic=BODI_OLD,
  refs=['https://woodsbagot.shallpay.cn/zh-cn/projects/hangzhou-bodi-centre/','https://www.bodichina.com.cn/集团产品/博地中心丽筠酒店/','https://www.skyscrapercenter.com/building/bodi-center-tower-a/15879','https://www.skyscrapercenter.com/building/bodi-center-tower-b/15878'],
  note='CVU确认A、B均150.2m（34/33层），原OSM180m标称高估。A/B对应OSM轮廓尚不独立确认；模型依实际西北侧与东南侧定位，层数分配近似。塔间裙房统一由C主塔模型承载一次。'),
'hz-tall-xiaoshan-001-604681796':dict(name='博地中心C塔（279.7m）',en='Bodi Center Tower C (279.7m)',architect='Woods Bagot',floors=57,height=279.7,structure='圆角三角剖面超高层玻璃商务塔，弧线顶部与共用低层商业裙房。',
  summary='真实279.7m C塔，圆滑收分的玻璃塔冠、细银竖带、深蓝青玻璃及一次性共用裙房。',summaryEn='Independent 279.7m C tower with rounded tapered crest, fine silver glazing ribs and one shared podium assembly.',
  recent=True,photos=[park('park-3','改造后下方近景中具有外侧浅色竖框的博地真实塔体与一侧望朝塔可辨；改造后对照证明该楼近期已建成外观。')],historic=BODI_OLD+[project_photo(MORE,'bodi-2','Woods Bagot 建筑项目照片','高位俯拍，'+HEIGHT_UNKNOWN,'实际两座独立塔围合的裙房、圆角边缘与真实玻璃幕墙。')],
  refs=['https://www.skyscrapercenter.com/building/bodi-center-tower-c/15877','https://woodsbagot.shallpay.cn/zh-cn/projects/hangzhou-bodi-centre/','https://www.bodichina.com.cn/集团产品/博地中心丽筠酒店/'],
  note='CVU 279.7m/57层、开发商约280m。OSM 604681815 位于C塔 604681796 主轮廓内，是重叠部件而非独立180m塔，因此C塔一次替换两者。真实共用低裙房按映射低部轮廓一次建模，同时扣除三座独立塔体；裙房实际高度和局部设备未测。'),
'aoti-cr-twin-towers':dict(name='润奥商务中心双塔（200/160m）',en='Run’ao Business Center Twin Towers (200/160m)',architect='原设计方未独立确认',floors=43,height=200.,structure='独立高低矩形幕墙塔楼与低位商业步行联系。',
  summary='真实润奥双塔，近江160m/33层、远江200m/43层，竖向银框及顶部轮廓亮化。',summaryEn='Real Run’ao paired towers, riverside 160m/33-storey, landward 200m/43-storey; vertical aluminum framing and upper roof lights.',
  recent=True,photos=[PANO,RIVER],historic=[image_ref(EXTRA,'aoti2022-0','百年建筑网 / 项目实景','2022-04','2022年4月4日竣工报道当期现场实景图，具体拍摄日未公开。','高位斜俯视，'+HEIGHT_UNKNOWN,'两塔屋面设备、竖向线条及真实配套低层。'),image_ref(EXTRA,'aoti2022-1','百年建筑网 / 项目实景','2022-04','2022年4月4日竣工报道当期现场实景图，具体拍摄日未公开。','高位斜俯视，'+HEIGHT_UNKNOWN,'远江高塔和近江低塔相互独立，顶边夜间显著亮化。')],
  refs=['https://www.100njz.com/22/0404/09/29D6DF29D3F686AC.html','https://k.sina.com.cn/article_2116828502_7e2c3d56001012n1x.html','https://tidenews.com.cn/news.html?id=2499182'],
  note='竣工报道确认近江侧约160m/33层、远江约200m/43层。OSM实际河面关系显示way/920617149较近江，应分配160m；way/920617148较远江，分配200m，修正原始OSM高度202/167反置问题。两塔中心间距约138m。公开资料空中步行连桥联系商业与场馆，非中上层双塔之间架空玻璃连廊，取消后者。相邻低商业楼仍由其独立GIS建筑渲染，照片证明上缘灯带。'),
'juri-asian-games-tower':dict(name='钱江大观 · 炬日大厦（150/100m）',en='Qianjiang Daguan · Juri Towers (150/100m)',architect='未独立确认',floors=30,height=150.,structure='高低两座实际矩形玻璃框架塔楼与商业低裙房连接。',
  summary='钱江大观A/B两塔，150m/100m与30/20层，深蓝玻璃、机械层深色带和平屋顶。',summaryEn='Qianjiang Daguan real 150/100m and 30/20-storey paired towers, blue glazing, darker mechanical strips and flat roofs.',
  recent=False,photos=[project_photo(EXTRA,'juri-0','钱江大观写字楼项目页','地面仰拍，'+HEIGHT_UNKNOWN,'两塔独立外观、蓝玻和浅色竖梃、实际开敞平顶与深色设备层。'),project_photo(EXTRA,'juri-1','钱江大观写字楼项目页','街道地面视角，'+HEIGHT_UNKNOWN,'真实低层玻璃连接构件和门厅雨棚。')],
  historic=[],refs=['https://www.qianjiangdaguan.cn/','https://m.kan3721.com/show-1770.html','https://hangzhouoffice.cn/buildings/HZ-XS-0015'],
  note='实勘项目页确认钱江大观即江峰商务名座/炬日大厦，2026-10-04运营核实。建设说明150m/100m双塔、售楼资料30/20层和层高约4.79m相互支持。原180m单塔与门式冠形不符；way/581734219另名协和辉丰，距炬日主塔约101m，必须释放。100m副塔映射way/581734226；连接低层外轮廓仍近似。当前照片未公布拍摄日期，不能将2026运营核实日当拍摄日。'),
'new-century-grand-hotel':dict(name='杭州开元名都大酒店（218m）',en='New Century Grand Hotel Hangzhou (218m)',architect='原设计方未独立确认',floors=47,height=218.,structure='棕灰石材窗格超高层酒店、金色阶梯式金字塔形屋冠及宽低裙房。',
  summary='真实酒店轮廓坐标迁正，棕灰四方格窗塔体及金色阶梯式屋冠、低层宴会厅裙房。',summaryEn='Corrected hotel site, square warm masonry window grid, layered golden pyramid crown and wide low hotel annex.',
  recent=False,photos=[project_photo(MORE,'hotel-0','迈点酒店项目页 / 酒店外景摄影','高位斜俯视，'+HEIGHT_UNKNOWN,'金色阶梯式屋冠、实际暖调矩形石材窗格、低层弧形宴会裙房。图片路径2026/6，拍摄日期未发布。')],
  historic=HOTEL_OLD,
  refs=['https://www.newcenturygrandhangzhou.cn/Contact.html','https://mapcarta.com/W1120937154','https://static.sse.com.cn/bond/bridge2/disclosure/announcement/c/202609/9c0e79_20260906_TIFN.pdf#page=93','https://i.meadin.com/hotelindex/1365','https://www.wikidata.org/wiki/Q15923809'],
  note='正确酒店OSM way/544319782 带 Wikidata Q15923809，名称和市心中路818号、landuse/1120937154独立相符，中心120.263817/30.182206；原坐标在约300m以西，5个无关替代足迹全部释放。新模型定位在真实酒店复杂裙房内部，方塔具体落脚位置据高位照片与多边形几何近似拟合，无独立塔脚测量，不声称厘米级对齐。运营方47层218m，金字塔冠从历史照片和2026项目图可见，移除旧虚构桅杆和停机坪。2026图像路径/证券资料中的照片拍摄日期不能独立确认，当前照片审核待补。'),
}

def glb_materials(path):
    with path.open('rb') as f:
        f.read(12);length,kind=struct.unpack('<II',f.read(8));j=json.loads(f.read(length))
    return [m.get('name','') for m in j.get('materials',[])]

def main():
    patches=[]
    migrated = {lm['id'] for lm in read(REGION/'landmarks/registry.json')['landmarks']
                if lm.get('generator') == 'pipeline/build_hangzhou_shixin.py'}
    for entry in PATCH['landmarks']:
        if entry['id'] in migrated:
            continue
        slug=entry['id'];d=DETAILS[slug];height=d['height']
        entry.update(name=d['name'],nameEn=d['en'],heightM=height,description=d['summary'],descriptionEn=d['summaryEn'])
        photo_names=[p.get('imageUrl') for p in d['photos']]
        audit=dict(officialName=d['name'],officialNameEn=d['en'],architect=d['architect'],architecturalHeightM=height,
                   floors=d['floors'],structuralSystem=d['structure'],
                   photoReviewDate='2027-01-01',recentPhotoVerified=d['recent'],
                   keyFeaturesVerified=[d['summary'],d['note']],
                   modelAssumptions=[d['note'],'使用本地原始OSM完整地面建筑轮廓与地形高度，ENU +X东、+Y高、-Z北，模型朝向已直接写入真实WGS84经纬坐标；yaw=0。窗框尺寸、屋面设备细节为照片视觉近似。'],
                   photoReferences=d['photos'],historicalPhotoReferences=d['historic'],
                   referenceSources=d['refs']+['https://www.openstreetmap.org/way/'+i for i in SOURCE_IDS[slug]],
                   nightLighting={'signature':('实际黄金塔冠暖光与少量室内窗光' if slug=='new-century-grand-hotel' else '对应真实外观的室内窗光与局部轮廓灯；其余夜景模式是模拟可调效果，非实际逐晚亮灯记录。'),
                                  'supportedModes':['daily','asian_games','golden_gala','cyber_pulse'],
                                  'emissiveMaterials':['mat_glass_clear_structural','mat_led_accent_secondary']})
        if slug=='nuode-wealth-center':
            audit['heightEvidenceStatus']='estimated from independently cross-checked floors and typical floor height; no measured roof height';audit['heightEstimateM']={'mainTower':155,'secondaryTower':110,'secondaryEstimatedFloors':25,'legacyOsmNominalM':[210,150]}
        if slug=='new-century-grand-hotel':audit['positionEvidenceStatus']='site verified; tower sub-footprint inferred'
        entry['audit']=audit
        patches.append(entry)
        p=REGION/'building'/f'{slug}.json'
        old=read(p)
        model=REGION/entry['file'];artifact=entry['stats']
        old.update(name=d['name'],nameEn=d['en'],architecturalAudit=audit)
        old['location'].update(lon=entry['lon'],lat=entry['lat'],baseAltM=entry['baseAltM'],yawDeg=0,cutoutRadiusM=0,replacesOsmIds=entry['replacesOsmIds'])
        old['modelArtifact'].update(sha256=hashlib.sha256(model.read_bytes()).hexdigest(),bytes=model.stat().st_size,
                                    vertices=artifact['vertices'],triangles=artifact['triangles'],primitives=artifact['primitives'],
                                    materialSlots=glb_materials(model),generator=GEN)
        old['provenance'].update(author=entry['author'],generator=GEN)
        put(p,old)
    put(PHOTOS/'registry-final-patch.json',{'landmarks':patches,'removeIds':PATCH['removeIds']})
    print('registry patch',len(patches),'entries; recent-photo verified',sum(d['recent'] for d in DETAILS.values()))

if __name__=='__main__':
    main()
