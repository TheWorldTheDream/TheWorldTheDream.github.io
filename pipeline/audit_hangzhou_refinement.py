#!/usr/bin/env python3
"""Audit Hangzhou's high-rise candidates and outstanding landmark evidence.

This is a research backlog, never a certificate of LoD3 completion. Run after
provenance:sync and the metropolitan build to refresh recorded quality counts.
The district source files are internal memberships of one Hangzhou inventory.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import gzip
import math
from pathlib import Path
import re

from hangzhou_reviewed_towers import reviewed_towers

ROOT = Path(__file__).resolve().parent.parent
CITY = ROOT / "asia/china/zhejiang/hangzhou"
DEFAULT_SOURCE = Path.home() / "Downloads/cn-drive-lab/maps/hangzhou"
BOUNDS = [119.67, 29.84, 120.70, 30.57]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(raw):
    if raw is None:
        return None
    value = str(raw).strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|metres|meters|ft|feet|')?", value)
    if not m:
        return None
    return round(float(m[1]) * (.3048 if m[2] in ("ft", "feet", "'") else 1), 3)


def oid(value):
    value = str(value)
    if value.startswith(("way/", "relation/")):
        return value.split("/")[-1]
    return re.sub(r"^[wr]", "", value)


def source_url(uid):
    return "https://www.openstreetmap.org/" + ("relation/" if uid.startswith("r") else "way/") + oid(uid)


def source_shape(row):
    points, area_sum, cx_sum, cy_sum = [], 0., 0., 0.
    for rings in row.get("rings", []):
        if not rings or len(rings[0]) < 4:
            continue
        for i, ring in enumerate(rings):
            coords = [(p[0] / 1e7, p[1] / 1e7) for p in ring]
            if len(coords) < 3:
                continue
            points.extend(coords)
            # Translate before shoelace evaluation to avoid cancellation in
            # tiny outlines whose longitude is approximately 120 degrees.
            x0, y0 = coords[0]
            local = [(x - x0, y - y0) for x, y in coords]
            pairs = list(zip(local, local[1:] + local[:1]))
            cross = [x * yy - xx * y for (x, y), (xx, yy) in pairs]
            twice_area = sum(cross)
            if abs(twice_area) < 1e-22:
                continue
            cx = x0 + sum((x + xx) * c for ((x, y), (xx, yy)), c in zip(pairs, cross)) / (3 * twice_area)
            cy = y0 + sum((y + yy) * c for ((x, y), (xx, yy)), c in zip(pairs, cross)) / (3 * twice_area)
            weight = abs(twice_area) * (1 if i == 0 else -1)
            area_sum += weight
            cx_sum += cx * weight
            cy_sum += cy * weight
    if not points:
        return None
    centre = [cx_sum / area_sum, cy_sum / area_sum] if area_sum else [sum(p[k] for p in points) / len(points) for k in (0, 1)]
    return {"centroid": centre, "bounds": [min(p[0] for p in points), min(p[1] for p in points),
                                           max(p[0] for p in points), max(p[1] for p in points)]}


def registrations():
    by_osm, records = defaultdict(list), []
    for path in sorted(CITY.glob("*/landmarks/registry.json")):
        region = path.parent.parent
        for lm in read(path).get("landmarks", []):
            dossier_path = region / "building" / (lm["id"] + ".json")
            dossier = read(dossier_path) if dossier_path.exists() else {}
            audit = dossier.get("architecturalAudit", {})
            record = {
                "id": lm["id"], "name": lm["name"],
                "storagePath": region.relative_to(CITY).as_posix() + "/" + lm["file"],
                "reportedQualityStatus": dossier.get("qualityStatus", "unreviewed"),
                "reportedRecentPhotoVerified": bool(audit.get("recentPhotoVerified")),
                "countsTowardBuildingCoverage": lm.get("countsTowardBuildingCoverage", True),
                "modelHeightM": lm.get("heightM"),
                "tallBuildingRank": lm.get("tallBuildingRank"),
                "independentBuildingId": lm.get("independentBuildingId"),
                "recordedArchitecturalHeightM": audit.get("architecturalHeightM"),
                "reportedTriangles": dossier.get("modelArtifact", {}).get("triangles", 0),
                "sourceIds": [oid(v) for v in lm.get("replacesOsmIds", [])],
                "dossier": dossier_path.relative_to(CITY).as_posix(),
            }
            records.append(record)
            for sid in record["sourceIds"]:
                by_osm[sid].append(record)
    return by_osm, records


def representative_backlog(rows, records):
    # These sources establish identity/design context only. They were not
    # reviewed as recent camera evidence and cannot certify current appearance.
    specifications = [
        ("hangzhou-west-station", "杭州西站站房与云门", ["w1006124832", "w1084433425", "w1070123393"], ["杭州西站"],
         ["https://zj.people.com.cn/n2/2022/0922/c228592-40135622.html"],
         "站房和云门分别登记。高架站场和落客平台不单独计入建筑配额。w1006124831 是地下地铁站，保留原身份。"),
        ("west-station-south-towers", "杭州西站南侧云门中心", [], ["云门中心"],
         ["https://cdn.keyland.com.cn/news/75293.html",
          "https://hznews.hangzhou.com.cn/chengshi/content/2026-11/20/content_9374216.htm"],
         "A、B、C、D 四塔按带尺寸总平面分别配准。位置有米级误差，施工期塔冠与裙楼待竣工后复核。"),
        ("west-station-north-towers", "杭州西站北综合体独立塔楼", [], ["金钥匙", "西站北"],
         ["https://hznews.hangzhou.com.cn/chengshi/content/2022-10/16/content_8376301_0.htm"],
         "2022 年报道的 399.8 米为规划建设高度。须逐塔核实实建高度、施工状态、建筑轮廓和近期外景照片。"),
        ("efc-independent-towers", "欧美金融城独立塔楼",
         ["w641923497", "w641923475", "w641923496", "w641923474", "w641923473",
          "w641923484", "w641923476", "w1527147976"], ["欧美金融", "英国中心"],
         ["https://www.archina.com/index.php?a=show&g=works&id=12712&m=index", "https://mza-us.com/work/hangzhou-efc/",
          "https://kknews.cc/zh-hk/design/jpk8ozl.html", "https://www.sidd.com.cn/kongjianyanjie/518.html"],
         "英国中心东座 T2、西座 T6 各 220 米。美国中心 T4、T5 和万创国际两幢 100 米公寓 T1、T3 分别登记。澳洲中心 T7 高度为估算。T8 仍待近距离实拍核对。商业连廊另计。"),
        ("liangzhu-museum", "良渚博物院", ["w433830824"], ["良渚博物院"],
         ["https://zjnews.zjol.com.cn/zjnews/202303/t20230308_25503017.shtml"],
         "戴卫·奇普菲尔德的博物院与安藤忠雄的良渚文化艺术中心是不同建筑；分别核实真实屋面与庭院。"),
        ("liangzhu-culture-centre", "良渚文化艺术中心", ["w617433507"], ["良渚文化艺术中心"],
         ["https://www.lzmuseum.cn/ZhouBianJingDian/2019472047475.html"],
         "官方博物院介绍可支持安藤忠雄设计者身份；不能用该历史介绍代替近两年实拍验收。"),
        ("liangzhu-ancient-city", "瓶窑良渚古城遗址与莫角山现存台地", [], ["莫角山", "良渚古城", "良月流晖"], [],
         "现存遗址地表、剖面与雕塑为非建筑，不计建筑精修配额；不能重建不存在的古宫殿。入口建筑单栋身份及南城墙探坑位置仍须复核。"),
        ("cangqian-wanda-former-aux", "仓前万达与原奥克斯独立主塔", ["w1451294419", "w1451294421", "w643268748"], ["仓前万达", "奥克斯杭州"], [],
         "用户指定原奥克斯广场，不是文一西路1888号的另一万达；主塔与商业裙房分别建模，只有通过近期照片核验的独立楼计数。"),
        ("alibaba-xixi-campus", "阿里巴巴西溪园区独立楼栋", ["r18754982", "r18754983", "r18754984", "r18754985", "r18754986", "r18754987"], ["阿里巴巴西溪"], [],
         "C区六栋已制作照片启发的工作模型；80米为项目口径，逐栋标高与被遮挡首层继续复核。A/B区不因C区建模而自动视为完成。"),
        ("tianyuan-school-all-campuses", "天元公学钱学森路、西站、和睦三校区", [], ["天元公学"], [],
         "用户确认三个校区均纳入。校园按真实独立楼辨识；西站/和睦公共总平面近似配准不能冒充实测WGS84楼栋，所有位置及照片身份缺口明确保留。"),
        ("future-science-headquarters", "未来科技城总部与主要公共建筑", ["w642559808", "w1192238456"], ["未来科技城会议中心", "阿里巴巴云谷", "未来科技城国际人才园"], [],
         "按实际独立建筑和共用裙房识别实体，补充官方工程资料及近两年真实外景照片。"),
        ("hangzhou-gate", "杭州之门独立双塔", [], ["杭州之门"], [],
         "现有一个双塔模型登记不能自动证明两座独立塔楼均已取得一对一高楼登记；须分别复核塔楼部件、唯一排序及源替换。"),
        ("xiaoshan-airport", "萧山国际机场航站楼与塔台", ["w1177045534"], ["萧山国际机场", "机场塔台"], [],
         "航站楼、指廊、塔台、航空地表与机动车道路分别审核，保持已核验精修，未核验配套楼不计近期精模。"),
        ("olympic-hubs", "奥体场馆与杭州国际博览中心", ["w385665186", "w582090764", "w582242842"], ["莲花", "体育馆", "游泳馆", "国际博览"], [],
         "按独立建筑区分场馆、泳馆、网球馆和博览中心各期；已登记程序化体块不计实拍精修。"),
        ("leifeng-pagoda", "雷峰塔", ["w229726934"], ["雷峰塔"], [],
         "复核五层八面、地下基座与塔刹高度口径；近期照片复审须绑定最终模型SHA-256。"),
        ("zhijiang-cultural-centre", "之江文化中心", ["w966351856"], ["之江文化"], [],
         "需分别识别馆群独立建筑、庭院、通道、源轮廓与近期外景，不把一整个园区当一栋精模。"),
        ("hangzhou-central", "杭州中心", ["w1071415098"], ["杭州中心"], [],
         "源未带高度也须纳入城市代表建筑和独立百米塔楼人工补查，不能仅凭OSM高度标签判定无高楼。"),
    ]
    result = []
    for slug, name, explicit, terms, urls, note in specifications:
        matches = [r for uid, r in rows.items() if uid in explicit or
                   any(term in r.get("t", {}).get("name", "") for term in terms)]
        assets = [r for r in records if any(term in r["name"] for term in terms)]
        verified = [r["id"] for r in assets if r["reportedQualityStatus"] == "verified-recent"]
        result.append({
            "id": slug, "name": name, "status": "review-required",
            "sourceIdsForReview": sorted({r["id"] for r in matches}),
            "identityMatchesAreProvisional": True,
            "registeredAssets": sorted({r["id"] for r in assets}),
            "reportedVerifiedRecentAssets": sorted(set(verified)),
            "contextReferences": [{"url": u, "usage": "identity-and-engineering-context-only",
                                    "recentExteriorPhotoEvidence": False} for u in urls],
            "reviewNote": note,
        })
    return result


def build(source_root, review_date):
    index_path = source_root / "index.json"
    index = read(index_path)
    rows, memberships, conflicts, files = {}, defaultdict(set), [], []
    for path in sorted((source_root / "detail").glob("3301*.ndjson.gz")):
        files.append({"file": "detail/" + path.name, "sha256": sha(path)})
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row.get("k") != "building":
                    continue
                uid = row["id"]
                memberships[uid].add(path.name.split(".")[0])
                if uid in rows and rows[uid] != row:
                    conflicts.append(uid)
                rows.setdefault(uid, row)
    if conflicts:
        raise ValueError("Conflicting duplicate source building records: " + ", ".join(sorted(set(conflicts))))
    by_osm, records = registrations()
    reviewed = reviewed_towers(CITY)
    confirmed = {sid.replace('way/', 'w').replace('relation/', 'r'): tower
                 for tower in reviewed.values() for sid in tower['sourceIds']}
    candidates = []
    for uid, row in sorted(rows.items()):
        tags = row.get("t", {})
        height = measure(tags.get("height"))
        levels = measure(tags.get("building:levels"))
        floor_height = 3.8 if tags.get("building") in {"commercial", "office", "retail", "hotel"} else 3.2
        inferred = round(levels * floor_height, 3) if levels else None
        if max(height or 0, inferred or 0) < 100:
            continue
        geometry = source_shape(row)
        if geometry is None:
            centre, bounds, parts = None, None, 0
        else:
            centre = [round(v, 8) for v in geometry["centroid"]]
            bounds = geometry["bounds"]
            parts = len(row["rings"])
        in_scene = bool(centre and BOUNDS[0] <= centre[0] <= BOUNDS[2] and BOUNDS[1] <= centre[1] <= BOUNDS[3])
        matches = by_osm.get(oid(uid), [])
        candidates.append({
            "sourceId": uid, "sourceUrl": source_url(uid),
            "name": tags.get("name"), "sceneMembership": "inside" if in_scene else "outside",
            "administrativeSourceMemberships": sorted(memberships[uid]),
            "centroid": centre, "bounds": bounds, "polygonPartsCount": parts,
            "buildingType": tags.get("building"), "buildingPart": tags.get("building:part"),
            "sourceHeightTag": tags.get("height"), "sourceHeightM": height,
            "sourceLevelsTag": tags.get("building:levels"), "sourceLevels": levels,
            "levelsEstimateM": inferred, "assumedFloorHeightM": floor_height,
            "sourceMinimumHeightTag": tags.get("min_height"),
            "sourceLayer": tags.get("layer"), "sourceLocation": tags.get("location"),
            "independentArchitecturalHeightStatus": "pending-source-and-physical-tower-verification",
            "physicalTowerAndPodiumStatus": "pending-review-do-not-merge-by-overlap-alone",
            "registrationMatches": [{k: v for k, v in r.items() if k != "sourceIds"} for r in matches],
            "numericReplacementIdMatchRequiresTypeReview": bool(matches),
            "countsAsVerifiedIndependent100mTower": False,
        })
        tower = confirmed.get(uid)
        reviewed_matches = [r for r in matches if tower and r['id'] == tower.get('landmarkId')
                    and r['reportedQualityStatus'] == 'verified-recent'
                    and r['reportedRecentPhotoVerified'] and r['countsTowardBuildingCoverage']
                    and r['independentBuildingId'] and r['tallBuildingRank'] == tower.get('rank')]
        if tower and reviewed_matches and tower.get('heightM', 0) >= 100 and tower.get('heightUrl'):
            candidates[-1].update({
                'independentArchitecturalHeightStatus': 'confirmed-height-citation-and-independent-recent-model',
                'physicalTowerAndPodiumStatus': 'reviewed-independent-building-in-current-task-inventory',
                'numericReplacementIdMatchRequiresTypeReview': False,
                'countsAsVerifiedIndependent100mTower': True,
                'verifiedArchitecturalHeightM': tower['heightM'], 'heightCitation': tower['heightUrl'],
            })
    candidate_ids = {oid(r["sourceId"]) for r in candidates}
    screened = {confirmed[r["sourceId"]]["landmarkId"] for r in candidates
                if r["countsAsVerifiedIndependent100mTower"]}
    # Keep screening statistics independent of external height research.
    # Some real towers have low or missing OSM heights, or no building tag.
    outside_screen = [dict(tower, screeningReason=(
        'dimensioned-plan-without-mapped-building' if tower.get('sitePlan')
        else 'osm-height-and-levels-below-screening-threshold-or-missing'))
        for slug, tower in reviewed.items() if slug not in screened]
    shared = [{"landmarkId": r["id"], "candidateSourceIds": sorted(set(r["sourceIds"]) & candidate_ids),
               "reviewStatus": "review-tower-parts-versus-shared-podium-before-counting"}
              for r in records if len(set(r["sourceIds"]) & candidate_ids) > 1]
    quality = Counter(r["reportedQualityStatus"] for r in records)
    inside = [r for r in candidates if r["sceneMembership"] == "inside"]
    detailed_patches = []
    for path in sorted(CITY.glob("*/manifest.json")):
        manifest = read(path)
        slug = path.parent.name
        count = manifest.get("stats", {}).get("buildingsCount", 0)
        assets = [r for r in records if r["storagePath"].split("/")[0] == slug]
        recent = sum(r["reportedQualityStatus"] == "verified-recent" and r["countsTowardBuildingCoverage"] for r in assets)
        detailed_patches.append({
            "storagePatch": slug, "bounds": manifest["bounds"], "compiledFootprints": count,
            "registeredAssets": len(assets), "reportedRecentBuildingAssets": recent,
            "reportedRecentBuildingCoveragePct": round(100 * recent / count, 6) if count else None,
            "targetRecentBuildingsAt5Percent": math.ceil(count * .05),
            "showcaseTargetAt30Percent": math.ceil(count * .30) if slug == "xiaoshan" else None,
            "scopeNote": "Compatibility storage/detailed patch, not a separate city production or navigation unit. Registered assets need independent physical-building review before strict tower counts.",
        })
    metro_path = CITY / "metro.json"
    metro = read(metro_path) if metro_path.exists() else None
    denominator = metro.get("stats", {}).get("buildingsCount") if metro else None
    verified_buildings = sum(r["reportedQualityStatus"] == "verified-recent" and r["countsTowardBuildingCoverage"] for r in records)
    summary = {
        "uniqueSourceBuildingRecords": len(rows), "highRiseSourceCandidates": len(candidates),
        "sceneHighRiseSourceCandidates": len(inside), "outsideSceneHighRiseSourceCandidates": len(candidates) - len(inside),
        "sceneCandidatesWithoutRegisteredReplacement": sum(not r["registrationMatches"] for r in inside),
        "sceneCandidatesWithReportedRecentAsset": sum(any(m["reportedQualityStatus"] == "verified-recent" for m in r["registrationMatches"]) for r in inside),
        "sceneCandidateAdministrativeMemberships": dict(sorted(Counter(code for r in inside for code in r["administrativeSourceMemberships"]).items())),
        "candidateExplicitHeightTagHistogram": dict(sorted(Counter(str(r["sourceHeightM"]) for r in candidates if r["sourceHeightM"] is not None).items())),
        "registrationQualityCounts": dict(sorted(quality.items())),
        "reportedRecentPhotoVerifiedBuildingAssets": verified_buildings,
        "sharedRegistrationsNeedingTowerPartReview": len(shared),
        "currentTaskConfirmedVerifiedIndependent100mTowers": len(reviewed),
        "confirmedTowersOutsideOsmHeightScreen": len(outside_screen),
        "sceneCompiledFootprints": denominator,
        "newDetailedSceneMinimumRecentBuildingsAt5Percent": math.ceil(denominator * .05) if denominator is not None else None,
        "reportedRecentBuildingAssetsToSceneFootprintsPct": round(100 * verified_buildings / denominator, 6) if denominator else None,
        "newDetailedReleaseEligibility": "pending-refinement-and-evidence",
    }
    return {
        "schemaVersion": "theworld.refinement-backlog/v1", "id": "asia/china/zhejiang/hangzhou",
        "reviewDate": review_date, "sceneBounds": BOUNDS, "productionUnit": "hangzhou-city",
        "source": {**index["source"], "sourceIndexSha256": sha(index_path), "files": files},
        "method": {
            "identity": "Deduplicate exact typed OSM building IDs across the ten administrative membership files. These remain source objects, not a certified independent-tower count.",
            "threshold": "Include explicit source heights >=100m OR floor-count estimates >=100m. Floor estimates use 3.8m for commercial/office/retail/hotel and 3.2m otherwise. Neither establishes architectural height.",
            "scope": "Scene membership uses complete-source-object centroid within the stated metropolitan bounds. Candidate screening also retains records outside this scene; the scene is not all Hangzhou municipal territory.",
            "quality": "Reported asset quality is read from current building dossiers, not re-certified here. Run provenance:sync and the validation gate before relying on it. Source-ID replacement can refer to podiums/parts and does not establish an independent tower.",
            "limitations": "Missing or incorrect OSM height/floor tags can conceal tall buildings. Real structures must be researched beyond this automatic candidate list, especially current construction and major representative hubs.",
            "quotas": "New detailed releases need >=5% recent-photo-verified distinct building coverage plus every confirmed independent >=100m building and representative structure. The historical Xiaoshan showcase target is 30%. The current Yuhang task requires 10% of its complete 7,895-part source inventory (790 verified independent buildings); Wenyi West Road orders work without shrinking that denominator. Source-derived city context and work models do not satisfy these refinement gates.",
        },
        "summary": summary, "detailedStoragePatchCoverage": detailed_patches,
        "yuhangRefinementPlan": "yuhang-refinement-plan.json",
        "representativeStructures": representative_backlog(rows, records),
        "multiCandidateRegistrations": shared, "highRiseCandidates": candidates,
        "confirmedTowersOutsideOsmHeightScreen": outside_screen,
        "nextActions": [
            "Prioritise Hangzhou's Xiaoshan skyline, airport and major hubs, followed by Yuhang's western station and future science-city towers and Xihu's representative cultural buildings.",
            "Verify each candidate's physical tower, shared podium and architectural height against reliable project/engineering sources; cite any exclusion and retain uncertainties.",
            "Inspect exterior camera photos captured within two calendar years, recording capture dates, evidence, view type, camera-height uncertainty and observable structures.",
            "Author distinct tower assets, precise source-footprint cutouts and one-to-one tall-building ranks only after evidence is adequate; never use extra procedural registrations to fill the quota.",
            "Refresh this backlog after provenance sync and city build; run the complete project validation gate.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--review-date", default=date.today().isoformat())
    parser.add_argument("--output", type=Path, default=CITY / "refinement-backlog.json")
    parser.add_argument("--verify", action="store_true", help="Recompute and compare without changing the report")
    args = parser.parse_args()
    date.fromisoformat(args.review_date)
    result = build(args.source_root, args.review_date)
    if args.verify:
        if read(args.output) != result:
            raise SystemExit("Refinement backlog is stale; rerun the audit after source/asset changes")
    else:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
