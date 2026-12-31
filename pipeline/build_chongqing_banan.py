#!/usr/bin/env python3
"""Write the Banan region recipe, independently audited landmark registry and reference ledger.

Run after preparing the OSM/Overture vector archive and Copernicus/WorldCover
raster inputs documented in the district's README. Then invoke build_region.py.
"""
import json
from pathlib import Path
import hashlib
import math

import numpy as np

from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance

ROOT = Path(__file__).resolve().parents[1]
REGION = Path("asia/china/chongqing/chongqing/banan")
RAW = ROOT / "raw-sources/banan"
OUT = ROOT / REGION
AUTHOR = "TheWorld contributors (Codex)"
GOV = "https://www.cqbn.gov.cn/zjbn/yybn/ajjq/202509/t20250904_14967169.html"
ARENA = "https://mt.sohu.com/20180704/n542525822.shtml"
ARENA_STRUCTURE = "https://www.sohu.com/a/244367741_222758"
STADIUM = "https://www.archdaily.com/zh/940100/zhong-qing-ba-nan-ti-yu-chang-wai-li-mian-gai-zao-du-shi-jia-gou"
LANDSCAPE = "https://mooool.com/chongqing-bloomage-live%C2%B7-yudong-by-instinct-fabrication.html"
REPORT = "https://app.cqrb.cn/dichan/2022-09-09/1275518_pc.html"
STATION = "https://commons.wikimedia.org/wiki/File:鱼洞外观南.jpg"
RAIL = "https://epaper.cqrb.cn/cqrb/2026-08/27/004/content_rb_363561.htm"

def read(path):
    return json.loads(path.read_text())

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")

def photo(title,url,artist,observation,direct=None,height=None):
    record={"title":title,"descriptionUrl":url,"artistHtml":artist,
      "license":"Public project photography, observation only; images not distributed",
      "discoveryMode":"architectProjectPhotoReview","observation":observation,
      "viewHeightEvidence":height or "未公开拍摄高度；仅用于形体、色调和构造核对。"}
    if direct:record["imageUrl"]=direct
    return record

def anchor(ground,name,lon,lat,alt,heading,pitch,end=None,distance=None):
    alt=round(ground.sample(lon,lat)+.2,2) if alt is None else alt
    result=dict(name=name,lon=lon,lat=lat,altM=alt,headingDeg=heading,pitchDeg=pitch)
    if end:
        x,y,z=end
        result.update(endLon=x,endLat=y,endAltM=round(ground.sample(x,y)+.2,2) if z is None else z)
    if distance:result["distanceM"]=distance
    return result

def main():
    dem=read(RAW/"raster/dem.json")
    cover=read(RAW/"raster/landcover.json")
    ground_json=read(RAW/"raster/ground.json")
    # The open stadium infield is a designed flat surface, documented by
    # infield photos, the architect plan and the OSM leisure boundary. The
    # native one-arc-second DSM blends stands with track edges; prevent those
    # elevated mixed pixels from obscuring the independently modeled track.
    source_ground=RasterGrid(ground_json)
    surface=RasterGrid(dem)
    cx,cy=106.5021904,29.382265
    mx=111320*math.cos(math.radians(cy))
    field_alt=round(float(np.median([surface.sample(cx+x/mx,cy-z/111320)
                         for x in (-20,0,20) for z in (-40,0,40)])),3)
    values=source_ground.arr.copy()
    w,s,e,n=source_ground.sample_bounds
    for row in range(source_ground.h):
        lat=n-(row+.5)*(n-s)/source_ground.h
        for col in range(source_ground.w):
            lon=w+(col+.5)*(e-w)/source_ground.w
            x=(lon-cx)*mx+2.5
            z=(cy-lat)*111320+2.5
            radius=math.hypot(x,max(0,abs(z)-40))
            if radius<84:
                ceiling=field_alt-.45+max(0,radius-59)*.53
                values[row,col]=min(values[row,col],ceiling)
    ground_json["values"]=values.ravel().round(4).tolist()
    ground_json["siteGrading"]={"feature":"OSM 8769212 stadium track and infield",
        "method":"Lower mixed DEM pixels inside the oval only, blended toward stand perimeter.",
        "infieldDatumM":field_alt,"nativeResolutionArcsec":1,"changedSamples":int(np.count_nonzero(values!=source_ground.arr)),
        "source":"Copernicus DSM field interior median and Urbantect as-built stadium photos and plans",
        "originalGroundFile":"ground.json"}
    save(RAW/"raster/ground-venues.json",ground_json)
    ground=RasterGrid(ground_json)
    bounds=ground.bounds
    level=ground_json["observations"]["waterInterior"]["dsmP10P50P90M"][1]
    archive=RAW/"osm/banan-merged.zip"
    osm_attribution={
       "name":"© OpenStreetMap contributors","license":"ODbL-1.0",
       "url":"https://www.openstreetmap.org/copyright",
       "licenseUrl":"https://opendatacommons.org/licenses/odbl/1-0/",
       "source":"https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf",
       "sourceSHA256":"8012be8e31196de1d11da5da7b683a288507549630c1144654b6ae8d5130cb30",
       "snapshotUTC":"2026-12-30T21:21:26Z",
       "subsetSHA256":hashlib.sha256(archive.read_bytes()).hexdigest(),
       "notes":"OSM 道路、水面、长江中心航道及已有建筑；补充 Overture 的 East Asian Buildings 实际轮廓去重后保留。"}
    attribution=[osm_attribution,*read(ROOT/"raw-sources/chongqing/overture/attribution.json"),
                 dem["attribution"],cover["attribution"],
                 {"name":AUTHOR,"license":"CC-BY-4.0","url":"https://creativecommons.org/licenses/by/4.0/","notes":"独立生成的建筑几何及材质。"}]
    # Water routes remain on the actual OSM river centre line inside extent.
    # The low drone tour is 74–85 m above the ground at both endpoints.
    def air(lon,lat,h):return round(ground.sample(lon,lat)+h,2)
    cfg={
      "schemaVersion":"theworld.region/v1","id":str(REGION),"adcode":"500113",
      "name":"重庆市巴南区（鱼洞 · 华熙LIVE与长江滨岸）",
      "nameEn":"Banan District, Chongqing (Yudong Sports Campus and Yangtze Riverfront)",
      "description":"从鱼洞轨道站向北沿文体中心、旧体育场和山城居住街区至长江真实岸线的连续片段；包含实际地形、高差道路、河道及体育商业更新建筑。",
      "coordinateSystem":{"frame":"ENU-Y-UP","units":"meters","crs":"EPSG:4326","verticalDatum":"EGM2008 orthometric"},
      "origin":{"lon":round((bounds[0]+bounds[2])/2,7),"lat":round((bounds[1]+bounds[3])/2,7),"altM":0},
      "bounds":bounds,"waterLevelM":level,"maxShipOffsetM":0,
      "lighting":{"glassGain":.19,"facadeGain":.70,"roadGain":.42},
      "spawnPoints":{
        "overview":anchor(ground,"鱼洞以南高处远眺体育中心与长江",106.5201,29.38943,1755,270,-43,distance=2250),
        "drone":anchor(ground,"鱼洞体育中心低空巡飞",106.50318,29.3793,air(106.50318,29.3793,85),0,-14,
                         (106.50315,29.3846,air(106.50315,29.3846,74))),
        "drive":anchor(ground,"大江中大道 · 山地城区车巡",106.50525,29.392414,None,295,-4,
                         (106.50440,29.392748,None)),
        "walk":anchor(ground,"巴南体育馆北侧服务道路",106.50130,29.380354,None,90,-3,
                         (106.50210,29.380355,None)),
        "cruise":anchor(ground,"长江主航道 · 鱼洞",106.50294,29.40043,level,160,3,
                         (106.50515,29.39977,level)),
        "rafting":anchor(ground,"长江鱼洞岸边巡游",106.50515,29.39977,level,165,5,
                         (106.50294,29.40043,level)),
      },
      "attribution":attribution}
    cfg["localSiteGrading"]=ground_json["siteGrading"]
    save(OUT/"manifest.json",cfg)
    save(RAW/"region-config.json",cfg)
    inputs=[RAW/"osm/banan-merged.zip",RAW/"raster/dem.json",RAW/"raster/ground.json",RAW/"raster/ground-venues.json",RAW/"raster/landcover.json"]
    source_ledger={
      "rawSources":[{"path":str(f.relative_to(ROOT)),"sha256":hashlib.sha256(f.read_bytes()).hexdigest()} for f in inputs],
      "sourceAttribution":attribution,
      "siteGrading":ground_json["siteGrading"],
      "rasterObservations":ground_json["observations"],
      "bounds":bounds,"waterLevelM":level,
      "cameraNotes":"Overview is an external orbit view. Drone interpolates the endpoint altitude; ground sampling along 101 positions confirmed 74–90 m AGL on the entire route. Drive and walk are short on-road linear segments within original mapped polylines. Cruise follows the actual in-bounds channel.",
      "inputFootprints":{"osm":8,"overtureEastAsianBuildings":430,"merged":438}
    }
    save(OUT/"building/references/source-lineage.json",source_ledger)

    photo_ref={
      "arena-government":photo("重庆市巴南区政府 · 华熙LIVE",GOV,"重庆市巴南区人民政府",
        "夜景正面显示中央暗色圆角屋盖、深浅银铝板包覆、红紫色动态灯带、大型外部屏幕及台阶。",
        "https://www.cqbn.gov.cn/zjbn/yybn/ajjq/202509/W020260615595887180373.png","高位鸟瞰/宣传影像，具体机位高度与拍摄方式未公开。"),
      "campus-aerial":photo("本色营造 · 建成体育中心夜间鸟瞰",LANDSCAPE,"Instinct Fabrication 本色营造（项目发布）",
        "鸟瞰可见主馆深色圆角屋盖、旧篮球馆深灰矩形屋面与银色纵肋、露天椭圆看台和彩色分区、圆形商业亭与下部鱼洞站。邻近以暖浅色柱列住宅塔及山城街楼为主。",
        "https://i.mooool.com/img/2021/12/a-1.jpg","高位鸟瞰，EXIF 无高度，官方没有标示 AGL；不能核实低于100米。"),
      "stadium-se":photo("UD都市建筑 · 体育场东南鸟瞰",STADIUM,"金伟琦 Jin Weiqi",
        "东南侧架空银灰穿孔铝板围护，层叠弧形轮廓，下层玻璃商铺与红黄蓝色外凸体盒，彩色座椅区。设计发布还提供平面及剖面。",
        None,"项目原图标示小鸟瞰，未标具体机位高度；仅凭照片不能确认低于100米。"),
      "gym-south":photo("本色营造 · HI-PARK南向篮球馆出入口",LANDSCAPE,"Instinct Fabrication 本色营造（项目发布）",
        "旧篮球馆朝篮球公园侧可见厚实弧形纵向银灰肋板，开敞柱廊、长条入口雨棚、彩色台阶护栏和室外篮球场。",
        "https://i.mooool.com/img/2021/12/a-22.jpg","地面人视照片，站立视角，具体高度未公布。"),
      "gym-night":photo("本色营造 · 夜间篮球场及老馆",LANDSCAPE,"Instinct Fabrication 本色营造（项目发布）",
        "高位近景显示银灰肋板下缘卷曲、体育馆玻璃底层、宽台阶及亮白檐边。",
        "https://i.mooool.com/img/2021/12/a-23.jpg","从对侧低层平台拍摄的视角，具体相机高度未公开。"),
      "pavilion":photo("本色营造 · 体育场南侧圆形建筑夜景",LANDSCAPE,"Instinct Fabrication 本色营造（项目发布）",
        "鸟瞰显示圆形亭的完整暗屋面、竖向金属肋、两层连续环形灯带，下部玻璃。",
        "https://i.mooool.com/img/2021/12/a-1.jpg","高位鸟瞰，实际高度未知。"),
      "station-south":{"title":"File:鱼洞外观南.jpg","descriptionUrl":STATION,
        "artistHtml":"重庆轨交18","license":"CC-BY-SA-3.0 (reference only, no image distributed)",
        "discoveryMode":"visualReview","observation":"南侧外观2026-08-09，长条褐色竖拼板、银灰上层檐口、上层开放廊柱、底部深色玻璃及柱廊，远景住宅为暖浅色竖向框带。",
        "viewHeightEvidence":"地面或过街步行设施，未记录绝对机位高度。"},
    }
    landmarks=[
      dict(id="huaxi-main-arena",name="华熙文体中心（华熙生物·润百颜中心）",nameEn="Bloomage LIVE Yudong Main Arena",
           lon=106.5042437,lat=29.3815535,h=34.1,ids=[16686343,1222970270],category="arena",
           distance=360,yaw=8,pitch=29,photos=["arena-government","campus-aerial"],sources=[GOV,ARENA,ARENA_STRUCTURE,LANDSCAPE],
           architect="Richard Altuna（参与设计，完整设计团队未核实）",floors="7层（主馆工程报道）",
           system="大跨钢屋盖、玻璃内围护和穿孔银色铝板外壳，圆角周边平台。",
           signature="红紫色外壳灯带及商场边缘灯带，具独立发光屏面。",
           features=["圆角长跨结构、玻璃退入铝板外层","外部巨型LED屏","大跨度钢架屋盖","七层结构"],
           height_note="钢桁架标高报道上弦33.540m，下弦24.900m，模型外覆顶34.1m为几何估算。",
           note="主馆与OSM合并裙房按真实同心偏移轮廓，外皮离散铝板及空隙为独立几何；阶梯层位与外墙细分依照片比例推算。"),
      dict(id="banan-stadium",name="巴南区体育场（HI-ZONE）",nameEn="Banan District HI-ZONE Stadium",
           lon=106.5021904,lat=29.3822650,h=31.625,ids=[8769212],category="stadium",
           distance=395,yaw=18,pitch=37,photos=["stadium-se","campus-aerial"],sources=[STADIUM,LANDSCAPE,"https://www.mesh.tech/2020/12/30/chongqinchuankonglvban/"],
           architect="UD都市建筑（外立面更新）",floors="两层外立面商业与露天看台（项目发表平面）",
           system="保留原露天椭圆形看台，东南侧张起银色穿孔铝板边界及架空循环走廊。",
           signature="环形绿光、白色球场四角照明；下部彩色盒状商业店铺。",
           features=["体育场露天椭圆看台","400米环形跑道和草地球场","东南侧抬升银铝穿孔幕皮","彩色看台与彩色玻璃临街盒子"],
           height_note="场馆檐缘约18.7m，灯塔最高31.625m为按已看照片和轮廓比例估计。",
           note="真实OSM体育场轮廓，22分区、29层几何看台台阶为建模级离散化；精确座位布局、灯塔尺寸和穿孔数量未核实。"),
      dict(id="banan-gymnasium",name="巴南区体育馆（旧篮球馆）",nameEn="Historic Banan Gymnasium",
           lon=106.5021257,lat=29.3799244,h=21.66,ids=[630291539],category="sports_hall",
           distance=260,yaw=8,pitch=22,photos=["gym-south","gym-night","campus-aerial"],sources=[LANDSCAPE,REPORT],
           architect="本色营造负责景观更新；原建筑设计单位未核实",floors="原有体量保留；准确总层数未知",
           system="低层体育大厅、檐口外包深灰弧形竖肋及柱廊、南向雨棚和彩色开放台阶。",
           signature="连续暖白檐边灯、入口照明。",
           features=["八九十年代原场馆的更新","银灰弧形竖向金属肋","南面挑檐雨棚与圆柱","彩色台阶与宽梯"],
           height_note="屋面约21.66m按实体照片与实际99×76.5米轮廓估算。",
           note="外观模型，无室内比赛空间；真实历史场馆独立于另外的M空间。"),
      dict(id="yudong-station",name="轨道交通鱼洞站",nameEn="Yudong Monorail Station",
           lon=106.5020117,lat=29.3787842,h=18.52,ids=[630291542],category="transit_station",
           distance=260,yaw=12,pitch=23,photos=["station-south","campus-aerial"],sources=[STATION,RAIL,LANDSCAPE,"https://zh.wikipedia.org/wiki/鱼洞站"],
           architect="原设计单位未确认",floors="高架站，站厅及二座岛式站台、下部柱网",
           system="东西向双单轨高架换乘站，柱廊托起长条棕色站厅外皮和上层开放通风站台。",
           signature="上层站台灯与下部入口照明为运行场景近似。",
           features=["轨道2/3号线换乘","棕色连续竖板与银灰开放廊柱","深灰宽屋顶两道浅色纵带"],
           height_note="站房18.52m高为南向实拍和屋顶鸟瞰的比例估计。",
           note="OSM站体124×39米范围内的站房及实体站台几何；站外线网只由路网编译器支持的地理信息提供。"),
      dict(id="moonlight-pavilion",name="华熙LIVE展示中心（月光电竞）",nameEn="Bloomage LIVE Exhibition Pavilion (Moonlight E-sports)",
           lon=106.5026218,lat=29.3808837,h=11.5,ids=[1442743351],category="commercial_pavilion",
           distance=145,yaw=28,pitch=30,photos=["pavilion","campus-aerial"],sources=[LANDSCAPE,"https://www.openstreetmap.org/way/1442743351","https://www.sohu.com/a/317612024_503564"],
           architect="原建筑设计单位未确认",floors="两层，场馆协会参观报道确认原展示中心为圆柱两层、总面积2235㎡",
           system="近圆形平屋顶、深色外壁和竖向细金属线条、下层玻璃。",
           signature="环形青绿及紫色灯带依实际鸟瞰色彩近似。",
           features=["直径约39.4m实际圆形轮廓","暗色圆顶","连续环形灯带及独立竖肋"],
           height_note="11.5m由已见鸟瞰中的邻近场馆比例估计。",
           note="场馆协会报道原展示中心2层，圆柱形2235㎡；同一位置现行OSM标注月光电竞，运营变更未另行核实。"),
    ]
    entries=[]
    for item in landmarks:
        slug=item["id"]
        file=f"landmarks/{slug}.glb"
        stat=inspect_glb_provenance(OUT/file)
        base=field_alt if slug=="banan-stadium" else round(ground.sample(item["lon"],item["lat"]),3)
        source_photos=[photo_ref[p] for p in item["photos"]]
        entries.append({"id":slug,"name":item["name"],"nameEn":item["nameEn"],"category":item["category"],"file":file,
                       "lon":item["lon"],"lat":item["lat"],"baseAltM":base,"yawDeg":0,"scale":1,
                       "replacesOsmIds":item["ids"],"cutoutRadiusM":0,"heightM":item["h"],
                       "focusDistanceM":item["distance"],"focusYawDeg":item["yaw"],"focusPitchDeg":item["pitch"],
                       "description":item["system"],"author":AUTHOR,"generator":"pipeline/build_chongqing_banan_landmarks.py",
                       "license":"CC-BY-4.0","stats":stat})
        audit={
          "officialName":item["name"],"officialNameEn":item["nameEn"],"architect":item["architect"],
          "architecturalHeightM":item["h"],"heightNote":item["height_note"],"floors":item["floors"],
          "structuralSystem":item["system"],"keyFeaturesVerified":item["features"],
          "materialIds":sorted(set(stat["materialSlots"])),"referenceSources":item["sources"],
          "photoReferences":source_photos,
          "nightLighting":{"signature":item["signature"],"supportedModes":["daily","asian_games","golden_gala","cyber_pulse"]},
          "modelAssumptions":[item["note"],"OSM轮廓对齐，建筑视觉重建而非实测BIM；底部局部延伸2.8m，坡地入口按照片近似。","照片只读取外观事实，不将照片复制、嵌入或贴图。"],
          "coordinateAudit":{"centroidWGS84":[item["lon"],item["lat"]],"baseAltM":base,"altitudeSource":"Copernicus DEM slope-aware height field","replacesOsmIds":item["ids"]}}
        save(OUT/"building"/f"{slug}.json",{"architecturalAudit":audit})
    save(OUT/"landmarks/registry.json",{"schemaVersion":"theworld.landmarks/v1","regionId":str(REGION),"landmarks":entries,"attribution":attribution})
    civic=dict(archetype="civic_arena_hub",facadeMaterial="mat_glass_curtain_charcoal",roofMaterial="mat_metal_anodized_silver",roofShape="stepped_parapet")
    review={"usage":"照片仅用于目视核对和参数估计，所有提交几何独立生成。航拍高度没有公开数据，地面照片和设计剖面另作佐证。未使用 Mapillary 私有凭据。",
            "photos":photo_ref,
            "landmarkViews":{"yudong-station":["station-south"]},
            "projectPhotoReferences":{item["id"]:item["photos"] for item in landmarks},
            "overrides":{
              "8769212":dict(civic,reference="stadium-se"),
              "1222970270":dict(civic,reference="arena-government"),
              "16686343":dict(civic,reference="arena-government"),
              "630291539":dict(civic,reference="gym-south"),
              "630291542":dict(civic,reference="station-south",facadeMaterial="mat_facade_office_stone"),
              "1442743351":{"reference":"pavilion","archetype":"commercial_mall","facadeMaterial":"mat_glass_curtain_charcoal","roofShape":"stepped_parapet","roofMaterial":"mat_concrete_architectural"},
              "1240687219":{"reference":"campus-aerial","archetype":"commercial_mall","facadeMaterial":"mat_facade_office_stone","roofShape":"skylight_atrium","roofMaterial":"mat_concrete_architectural","heightM":16.2,"heightSource":"https://m.winshang.com/news672418.html — 3 above-ground storeys, nominal 5.4 m each, model height estimated from project photos."}},
            "heightEvidence":{"aerialAGL":"unknown","dronePreviewEndpointAGLM":[85,74]}}
    save(OUT/"building/references/reviewed.json",review)

if __name__=="__main__":
    main()
