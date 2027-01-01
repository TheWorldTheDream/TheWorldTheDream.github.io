#!/usr/bin/env python3
"""Attach independently reviewed camera photographs and source checks to terminal GLBs."""
from __future__ import annotations
import hashlib
import json
from datetime import date
from pathlib import Path

from build_hongqiao_terminals import REGION, RAW, AUDIT, TERMINALS, REPO_ROOT, load, save
from sync_building_provenance import inspect_glb_provenance
from photo_quality import reviewed_photo_set

REGION_ID = "asia/china/shanghai/shanghai/hongqiao-airport"
REVIEW_DATE = "2027-01-01"
COMMONS = load(AUDIT / "commons-reviewed-candidates.json")
JET = REPO_ROOT / "raw-sources/shanghai/hongqiao-review/rail-tower/tower-2026-jet.jpg"
USAGE = "公开实拍仅用于独立建筑事实核对和目视比例观察；无照片像素、视频或第三方模型进入资产。"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commons(page_id, capture, evidence, observation, view, height):
    row = COMMONS[page_id]
    return {
        "title": row["title"].removeprefix("File:"),
        "descriptionUrl": row["descriptionUrl"],
        "imageUrl": row["thumbUrl"],
        "artistHtml": row["artistHtml"],
        "license": row["license"],
        "usage": USAGE,
        "captureDate": capture,
        "dateEvidence": evidence,
        "sourceType": "camera-photo",
        "viewType": view,
        "observation": observation,
        "viewHeightEvidence": height,
        "imageSha256": sha(AUDIT / f"photos/commons-{page_id}.jpg"),
    }


def aerial(t1):
    return {
        "title": "ZSSS Airport Overview, Qian",
        "descriptionUrl": "https://www.jetphotos.com/photo/12211805",
        "imageUrl": "https://cdn.jetphotos.com/full/6/1565462_1787671067.jpg",
        "artistHtml": "Qian, JetPhotos",
        "license": "摄影版权保留；仅公开外部事实参照，不再分发。",
        "usage": USAGE,
        "captureDate": "2026-07-24",
        "dateEvidence": "JetPhotos作者实拍条目明确标出 Photo Date 2026-07-24，机场身份为Shanghai-Hongqiao - ZSSS；照片页面有相机资料及作者署名。",
        "sourceType": "camera-photo",
        "viewType": "oblique-aerial",
        "viewHeightEvidence": "高位斜摄可见机场两条跑道及周边建筑，未公布相机AGL或飞行参数，不能认定为100m以下低空航拍。",
        "observation": (
            "同帧东航站区可看到T1的L形主楼、较低的延长指廊及西侧机坪停靠位置；主体屋面颜色为浅银灰，航空侧外墙有连续窗带。照片分辨率不足以测定屋面机械设备的确切尺寸和排列。"
            if t1 else
            "西航站区T2从宽阔主楼向南北展开狭长的两大指廊，分别折向东并在外端延伸，机坪侧连续浅色屋面和玻璃围护清楚可辨；西侧与独立铁路站房相接，轮廓比例对应OSM且确认两者独立。"
        ),
        "imageSha256": sha(JET),
    }


def review_t1():
    return {
        "architect": "2014–2018年改造：华东建筑设计研究院有限公司",
        "floors": 2,
        "structuralSystem": "既有多期钢筋混凝土楼体连成一体，大跨钢屋盖局部抬升，出发大厅立面与悬挑罩棚联合受力。航空侧以玻璃幕墙和登机廊桥为主，陆侧设金属水平遮阳构件及斜撑挑檐。",
        "keyFeaturesVerified": [
            "2026-05-06近距离陆侧实拍可见虹桥机场中英文字标、蓝灰玻璃、银白水平遮阳鳍片以及连续挑檐下的斜向支撑，模型绘制独立窗梃、遮阳板和入口V形撑。",
            "2026-07-24斜摄整场实拍可辨识T1两翼分布、总体浅银金属屋盖及西侧停机坪；真实OSM L形源面完整保留。",
            "机场集团2018年竣工报道确认两层出发/到达、改造保留13个近机位；2017年报道说明A区部分单头桥改为双头桥及改造共13座登机桥。",
            "机场集团与原设计团队说明既有屋面局部抬高、斜坡大厅、顶部天窗和通风塔，模型表达错层屋盖、多个独立金属屋面分区与采光/通风罩。",
        ],
        "referenceSources": [
            "https://www.openstreetmap.org/way/93184730",
            "https://www.shairport.com/xwg/info_itemid_18948.html",
            "https://www.shanghaiairport.com/xwg/info_itemid_18913.html",
            "https://www.shanghaiairport.com/mtjj/info_itemid_20247.html",
            "https://www.archiposition.com/items/20201215095431",
            "https://archcy.com/classic_case/anlishangxi/gn_jz/bf1a46fd2666c27b",
        ],
        "photoReferences": [
            commons("192756889", "2026-05-06",
                    "Wikimedia Commons文件页原始照片时间2026-05-06 12:08:07，Api DateTimeOriginal与文件标题2026年5月一致。",
                    "近距离晴天陆侧实景，长条英文机场名、水平银灰遮阳板逐层排列、深蓝玻璃上部窗带，入口下方连续罩棚与白色斜撑。",
                    "elevated", "从陆侧交通高架或其旁侧视角拍摄，护栏位于前景；离地高度未公布。"),
            aerial(True),
        ],
        "historicalPhotoReferences": [
            commons("75762256", "2019-01-11",
                    "Wikimedia Commons照片时间2019-01-11 14:15:28。",
                    "历史照片显示陆侧A/B楼出发层落客道路、连体挑檐、天窗及三角斜撑，可辅助结构形态核查。",
                    "ground", "地面/出发层步行视角，AGL未测。")
        ],
        "modelAssumptions": [
            "OSM way/93184730 的源标签为 estimation，代表地理源图近似轮廓，不等同竣工测量。航站楼外部实长和分区高差依当前源面、DSM采样和公开设计说明估计，模型最高点不冒充经过工程测量的屋顶标高。",
            "机坪侧登机桥依据13条距离实际源建筑最近的OSM停车位引导线定位，真实旋转头、伸缩节、支柱及桥端位置采用近似几何；多头桥配置没有逐一确认，不能作为现行机场登机桥数量或泊位导航数据。",
            "仅在主楼陆侧表达当前实拍遮阳鳍片、玻璃入口、斜撑挑檐和英文立体字；中文书法字标、精确室内布置、天窗位置和部件表面磨损缺少近景测绘。",
            "建筑内嵌的机场空管塔台由独立设施模型承载；本档只覆盖连续航站楼及附属指廊/桥。",
        ],
        "nightLighting": {
            "signature": "运营白色檐下灯带、入口标识及暖色候机区窗光；节目变色由标准引擎模式提供。",
            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
        },
    }


def review_t2():
    return {
        "floors": 3,
        "structuralSystem": "大跨度主楼和多层候机区向低层登机指廊过渡，机场侧为有独立金属梃的长玻璃幕墙，指廊外部连接可伸缩登机桥；西端交通连通体衔接铁路枢纽。",
        "keyFeaturesVerified": [
            "2026-01-04实际机坪照片在飞机后方清楚显示主楼蓝灰玻璃矩形分格、深色上檐、红色SHANGHAI标识、水平白色层间带与登机桥，模型使用真实三维窗梃和构造层间带。",
            "2026-07-24机场斜摄全景清楚显示T2高主楼与两端折线伸展的南、北指廊、浅银灰屋顶、机坪登机桥及西侧铁路换乘建筑；模型保留源relation的全部连体外缘与真实南侧附属部件。",
            "2026年上海机场集团招标明确T2的12.15m第三层是陆侧出发厅；官方机场规划资料列示T2约36.3万m²总建筑面积、54个登机桥。模型源平面占地面积约14.34万m²，不能与总建筑面积相混淆。",
            "2026-03-02实拍近距离照片显示实际银灰色伸缩桥端设备，模型表达独立伸缩段、旋转头、支柱、轮架和地面检修梯。",
        ],
        "referenceSources": [
            "https://www.openstreetmap.org/relation/21913345",
            "https://www.openstreetmap.org/way/1576050058",
            "https://www.openstreetmap.org/way/1576050064",
            "https://www.shanghai.gov.cn/nw9822/20200906/0001-9822_395090.html",
            "https://www.caac.gov.cn/PHONE/XWZX/MHYW/201003/t20100316_12580.html",
            "https://www.shairport.com/zhaobiao/info.aspx?itemid=18612",
            "https://www.gzw.sh.gov.cn/cmsres/26/2610967ad794439c83f75783932e9161/68637cb7f0f9b4fa0f14a822b3a068db.pdf#page=23",
        ],
        "photoReferences": [
            commons("192911576", "2026-01-04",
                    "Wikimedia Commons文件页DateTimeOriginal明确标注4 January 2026 (according to Exif data)。",
                    "机坪实拍，国航747后方T2主楼顶部SHANGHAI红字、长段深蓝灰玻璃、白色水平装饰/层间带和登机桥。",
                    "ground", "机坪/飞机窗附近的地面高度视角，AGL未测。"),
            aerial(False),
            commons("189737982", "2026-03-02",
                    "Wikimedia Commons文件页记录照片日期2026-03-02。",
                    "T2停放飞机右侧可见银灰色伸缩登机桥端、罩体、保障设备和机坪局部；独立作为桥端形态辅助证据。",
                    "elevated", "透过航站楼或机坪附近窗拍摄，桥端近距离视角，AGL未公布。"),
            commons("194885551", "2026-06-27",
                    "Wikimedia Commons文件页原始照片日期为2026-06-27 22:59:51。",
                    "夜间飞机窗外的T2远处连续运营灯光和机坪高杆灯，红、蓝标识局部可见；视角过远，不能确认每一台LED尺寸或位置。",
                    "aircraft", "已落地的飞机窗视角，实际相机离地高度未公布。"),
        ],
        "historicalPhotoReferences": [
            commons("25818421", "2013-02-03",
                    "Wikimedia Commons文件页时间2013-02-03 14:41:38。",
                    "历史实拍清楚显示指廊顶部金属檐带、连续玻璃幕墙与独立屋顶风口，及桥身的固定玻璃段、伸缩段。",
                    "elevated", "航站楼窗口/出发楼层视角，AGL未测。"),
            commons("22917696", "2012-11-17",
                    "Wikimedia Commons文件页原始日期2012-11-17 17:27:46。",
                    "历史陆侧实拍显示黑夜中的红色机场屋顶字标与连续出发层入口，作为夜间标识色彩的历史佐证。",
                    "ground", "陆侧步行/落客区域，AGL未测。"),
        ],
        "modelAssumptions": [
            "源relation/21913345 形状包括连体主楼及所有已映射指廊和西向联络体；两个building:part完整位于其内，按同一实体的屋盖分块表达。独立铁路站房不在模型范围。",
            "主楼与低层指廊屋面标高、坡度、金属接缝、机械通风罩位置依据真实DSM高差与照片比例近似拟合，未取得工程屋面全量测绘；屋面接缝密度为适应近景实时渲染的近似。",
            "官方规划列有54个登机桥；本模型仅表达40个由实际OSM近楼停车引导线推定的登机桥位置，每个伸缩/旋转头、支柱及桥端姿态为几何近似，未逐一核对实际多桥头配置和运营编号。不能作为机场运营或航空导航数据。",
            "主楼的SHANGHAI英文立体字、玻璃分格与灯带为实拍形态表达，中文标志、设备规格、精细室内结构未测绘。",
        ],
        "nightLighting": {
            "signature": "夜间红色主楼字标、白色屋檐和廊桥运营灯、候机区暖色室内透光；其他三种主题模式为引擎视觉调色。",
            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
        },
    }


def main():
    entries = []
    for osm_id, slug in TERMINALS.items():
        t1 = osm_id == 93184730
        source = load(AUDIT / f"{slug}-build.json")
        entry = source["entry"]
        stats = inspect_glb_provenance(REGION / entry["file"])
        assert stats == entry["stats"]
        assert 25000 <= stats["triangles"] <= 160000 and stats["bytes"] <= 8 * 1024 * 1024 and stats["primitives"] <= 16
        audit = review_t1() if t1 else review_t2()
        audit.update({
            "officialName": entry["name"],
            "officialNameEn": entry["nameEn"],
            "architecturalHeightM": entry["heightM"],
            "heightSource": "Estimated model maximum above local EGM2008 ground, based on source OSM plan, coarse DSM relative height samples and observed roof profile; not a surveyed roof elevation.",
            "modelMaximumY": entry["heightM"],
            "photoReviewDate": REVIEW_DATE, "recentPhotoVerified": True,
            "coordinateAudit": {
                "sourceOsmIds": entry["replacesOsmIds"],
                "sourceType": "OpenStreetMap ODbL 1.0; independently inspected original PBF area geometry",
                "sourceFootprintAreaM2": source["footprintAreaM2"],
                "sourceInternalParts": [] if t1 else ["1576050058", "1576050064"],
                "parkingPositionSourceOsmIds": source["inferredJetwayParkingPositionIds"],
                "roofZoneAreasM2": source["roofZoneAreasM2"],
                "pivotWGS84": [entry["lon"], entry["lat"]],
                "baseAltM": entry["baseAltM"],
                "verticalDatum": "EGM2008",
                "yawDeg": entry["yawDeg"],
                "dsmRelativeHeightSampleM": source["dsmRelativeHeightSampleM"],
                "method": "Geographic source area converted to local ENU Y-up meters, full mapped outline maintained, internal 2.7deg working rotation undone into vertex coordinates; actual low terrain sampled at source centroid and foundation extends -2.7m.",
                "sourceHashes": {
                    "osmScanGeoJSON": source["scanSha256"],
                    "groundJSON": source["groundSha256"],
                    "dsmJSON": source["dsmSha256"],
                    **({} if t1 else {"internalSourcePartsGeoJSON": sha(RAW / "excluded-structure-geometries.geojson")}),
                },
            },
            "materialIds": sorted(set(stats["materialSlots"])),
        })
        assert reviewed_photo_set(audit, date.fromisoformat(REVIEW_DATE))
        record = {
            "schemaVersion": "theworld.building-provenance/v1",
            "buildingId": f"cn-310100-{slug}",
            "slug": slug,
            "tier": "LoD3-Hero",
            "qualityStatus": "verified-recent",
            "regionId": REGION_ID, "adcode": "310100",
            "name": entry["name"], "nameEn": entry["nameEn"], "category": entry["category"],
            "location": {key: entry[key] for key in ("lon", "lat", "baseAltM", "yawDeg", "cutoutRadiusM", "replacesOsmIds")},
            "architecturalAudit": audit,
            "modelArtifact": {"file": entry["file"], "regionPath": REGION_ID + "/" + entry["file"], **stats},
            "provenance": {
                "author": entry["author"], "generator": entry["generator"],
                "skill": ".agent/skills/craft-landmark-lod3/SKILL.md", "license": entry["license"],
                "commercialUsePolicy": "Unlocked upon completing >=50% of 1 Qualifying City (see LICENSE-COMMERCIAL-RECIPROCITY.md)",
                "verifiedAt": REVIEW_DATE + "T00:00:00Z",
            },
        }
        record["location"]["crs"] = "EPSG:4326"
        save(REGION / f"building/{slug}.json", record)
        entries.append(entry)
        print(slug, stats["triangles"], stats["bytes"], stats["sha256"],
              "recent photos", len(audit["photoReferences"]))
    save(AUDIT / "terminal-entries.json", entries)


if __name__ == "__main__":
    main()
