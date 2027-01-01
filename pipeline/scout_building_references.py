#!/usr/bin/env python3
"""Scout Real-World Street-View, Aerial Imagery & Wikimedia Photo References for 3D Buildings.

Supports the `scout-building-references` Multi-Agent Skill:
  1. Harvests open-licensed architectural photos & facade metadata from Wikimedia Commons
     (GeoSearch around WGS84 coordinates + title search) and Wikidata/Wikipedia.
  2. Computes optimal street-level camera vantage points & compass headings (`headingDeg`)
     for open street-level imagery platforms (Mapillary API v4 / KartaView / OpenStreetCam).
  3. Maps semantic + visual building cues (curtain wall tint, terracotta brick, Jiangnan
     whitewall, industrial metal, stadium shell, balcony apartments) onto TheWorld's
     22 canonical `/materials/catalog.json` PBR slots and writes:
       - `<region-dir>/building/references/scouted-references.json`
       - `<region-dir>/building/references/style-overrides.json` (consumed automatically by `build_region.py`!)

Strict Copyright Rule (`docs/DATA_SOURCES.md`):
  - Photos & street-view imagery are scouted STRICTLY as visual reference to infer parametric
    dimensions, roof shapes, and canonical CC0 `/materials/` PBR slot bindings.
  - NEVER scrape or embed proprietary street-view bitmaps (Google/Baidu/Tencent) into `.glb` files.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from photo_quality import recent_reference, two_year_cutoff

USER_AGENT = "TheWorld3DCommonsReferenceScout/1.0 (https://github.com/theworld-3d/theworld; MIT/ODbL)"


def _http_get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 6.0) -> Optional[dict]:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return None


def search_wikimedia_commons(lon: float, lat: float, query_name: str, radius_m: int = 800, limit: int = 5) -> List[dict]:
    """Query Wikimedia Commons for open-licensed (CC0 / CC-BY / CC-BY-SA) photos near (lon, lat) or matching `query_name`."""
    results: List[dict] = []
    seen_titles = set()

    # 1. Coordinate GeoSearch on Wikimedia Commons
    geo_params = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "geosearch",
            "ggsprimary": "all",
            "ggsnamespace": "6",  # File: namespace
            "ggsradius": str(min(10000, max(100, radius_m))),
            "ggscoord": f"{lat:.6f}|{lon:.6f}",
            "ggslimit": str(min(50, limit * 5)),
            "prop": "imageinfo|coordinates",
            "iiprop": "url|extmetadata|mime",
            "iiurlwidth": "640",
            "format": "json",
        }
    )
    geo_data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{geo_params}")

    # 2. Title / Keyword Search on Wikimedia Commons if building has a name
    txt_data = None
    if query_name:
        txt_params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrsearch": f"{query_name}",
                "gsrnamespace": "6",
                "gsrlimit": str(min(50, limit * 5)),
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|mime",
                "iiurlwidth": "640",
                "format": "json",
            }
        )
        txt_data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{txt_params}")

    for payload, source_mode in ((geo_data, "geosearch"), (txt_data, "keyword")):
        pages = (payload or {}).get("query", {}).get("pages", {})
        for page in pages.values():
            title = page.get("title", "")
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            ii = (page.get("imageinfo") or [{}])[0]
            ext = ii.get("extmetadata") or {}
            lic = (ext.get("LicenseShortName") or {}).get("value", "")
            if (not re.match(r"^(?:CC0|CC BY(?:-SA)?\b|Public domain)", lic, re.I)
                    or re.search(r"(?:-NC|-ND)", lic, re.I)
                    or not str(ii.get("mime", "")).startswith("image/")):
                continue
            artist = (ext.get("Artist") or {}).get("value", "")
            # DateTimeOriginal describes image capture. Upload, revision and
            # page dates do not establish when a photograph was taken.
            original = str((ext.get("DateTimeOriginal") or {}).get("value", ""))
            match = re.match(r"^(\d{4})[-:](\d{2})[-:](\d{2})(?:\b|T)", original.strip())
            candidate = {
                    "title": title,
                    "discoveryMode": source_mode,
                    "thumbUrl": ii.get("thumburl") or ii.get("url", ""),
                    "descriptionUrl": ii.get("descriptionurl", ""),
                    "license": lic,
                    "artistHtml": artist[:160],
                    "captureDate": "-".join(match.groups()) if match else None,
                    "dateEvidence": "Wikimedia Commons imageinfo.extmetadata.DateTimeOriginal: " + original if match else "Original capture date unavailable",
                    "sourceType": "unreviewed-photo-candidate",
                }
            if recent_reference(candidate, datetime.now(timezone.utc).date()):
                results.append(candidate)
            if len(results) >= limit:
                return results
    return results


def build_streetview_vantages(lon: float, lat: float) -> dict:
    """Compute 4 cardinal street-level camera offsets (~85m away looking toward building center)
    and optional Mapillary API v4 query results if MAPILLARY_ACCESS_TOKEN is present."""
    d_lon = 85.0 / (111320.0 * max(0.2, math.cos(math.radians(lat))))
    d_lat = 85.0 / 110540.0
    vantages = [
        {"from": "south_street_looking_north", "camLon": round(lon, 6), "camLat": round(lat - d_lat, 6), "headingDeg": 0},
        {"from": "west_street_looking_east", "camLon": round(lon - d_lon, 6), "camLat": round(lat, 6), "headingDeg": 90},
        {"from": "north_street_looking_south", "camLon": round(lon, 6), "camLat": round(lat + d_lat, 6), "headingDeg": 180},
        {"from": "east_street_looking_west", "camLon": round(lon + d_lon, 6), "camLat": round(lat, 6), "headingDeg": 270},
    ]

    mapillary_hits: List[dict] = []
    token = os.environ.get("MAPILLARY_ACCESS_TOKEN", "").strip()
    if token:
        bbox = f"{lon - d_lon*1.5:.6f},{lat - d_lat*1.5:.6f},{lon + d_lon*1.5:.6f},{lat + d_lat*1.5:.6f}"
        m_url = (
            f"https://graph.mapillary.com/images?fields=id,compass_angle,geometry,thumb_1024_url,captured_at"
            f"&bbox={bbox}&limit=6"
        )
        m_data = _http_get_json(m_url, headers={"Authorization": f"OAuth {token}"})
        for item in (m_data or {}).get("data", []):
            captured = item.get("captured_at")
            try:
                capture_date = datetime.fromtimestamp(float(captured) / 1000, timezone.utc).date().isoformat()
            except (TypeError, ValueError, OverflowError, OSError):
                capture_date = None
            candidate = {
                    "imageId": item.get("id"),
                    "compassAngle": item.get("compass_angle"),
                    "thumb1024Url": item.get("thumb_1024_url"),
                    "license": "CC-BY-SA-4.0 (Mapillary)",
                    "descriptionUrl": f"https://www.mapillary.com/app/?pKey={item.get('id')}",
                    "captureDate": capture_date,
                    "dateEvidence": "Mapillary API captured_at (UTC)" if capture_date else "Capture date unavailable",
                    "sourceType": "camera-photo",
                    "viewType": "ground",
                }
            if item.get("id") and recent_reference(candidate, datetime.now(timezone.utc).date()):
                mapillary_hits.append(candidate)

    return {
        "mapillaryViewerUrl": f"https://www.mapillary.com/app/?lat={lat:.6f}&lng={lon:.6f}&z=17",
        "osmInspectionUrl": f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=18/{lat:.6f}/{lon:.6f}",
        "recommendedCameraVantages": vantages,
        "mapillaryApiImages": mapillary_hits,
    }


def infer_canonical_style_from_cues(name: str, btype: str, amenity: str, tourism: str, height_m: float, lat: float) -> dict:
    """Infer realistic canonical `/materials/` PBR facade, roof, and architectural morphology
    from real building semantics, satellite zone context, and Chinese urban typology."""
    nm = (name or "").strip()
    bt = (btype or "yes").lower()
    am = (amenity or "").lower()

    # 1. Traditional Jiangnan / Temple / Ancient Town / Xianghu Lakeside Cultural Buildings
    if any(k in nm for k in ("古寺", "古城", "寺", "庙", "祠", "阁", "亭", "山庄", "遗址", "水博", "陈桂春住宅")) and height_m < 45:
        return {
            "archetype": "jiangnan_heritage",
            "facadeMaterial": "mat_facade_jiangnan_whitewall",
            "roofMaterial": "mat_roof_clay_tile_jiangnan",
            "roofShape": "pitched_hip",
            "rationale": "Cultural/heritage or lakeside pavilion typology -> Jiangnan whitewashed wall + dark clay-tile roof",
        }

    # 2. Stadiums, Arenas, Museums, High-Speed Rail Hubs & Large Civic Halls
    if any(k in nm for k in ("体育", "游泳馆", "博物馆", "水族馆", "美术馆", "会议中心", "图书馆", "大剧院", "剧院", "会展", "博览", "杭州南", "汽车总站")):
        return {
            "archetype": "civic_arena_hub",
            "facadeMaterial": "mat_glass_curtain_teal",
            "roofMaterial": "mat_shell_ptfe_perforated",
            "roofShape": "curved_canopy",
            "rationale": "Major arena / museum / rail hub -> wide glazed concourse + white spatial diagrid shell roof",
        }

    # 3. Tech Parks, AI/Robotics Institutes & Digital Campuses
    if any(k in nm for k in ("信息港", "信息大楼", "支付宝", "富士康", "研究院", "科创", "科技", "软件", "数字", "智能")):
        return {
            "archetype": "tech_headquarters",
            "facadeMaterial": "mat_glass_curtain_charcoal",
            "roofMaterial": "mat_concrete_architectural",
            "roofShape": "stepped_parapet",
            "rationale": "Tech/R&D campus -> sleek obsidian-charcoal anodized aluminum & Low-E glass curtain wall",
        }

    # 4. Financial & Landmark Super-Tall / Golden CBD Headquarters
    if any(k in nm for k in ("财富", "金融", "银行", "商会", "金座", "望朝", "博亚", "万禹", "众安", "世纪之星", "诺德")):
        return {
            "archetype": "financial_gold_tower",
            "facadeMaterial": "mat_glass_curtain_gold",
            "roofMaterial": "mat_metal_champagne_bronze",
            "roofShape": "illuminated_crown",
            "rationale": "Financial HQ / CBD tower -> warm champagne-gold reflective curtain wall + illuminated crown",
        }

    # 5. Schools, Universities, Colleges & Hospitals
    if bt in ("school", "kindergarten", "university", "college", "hospital") or am in ("school", "university", "hospital") or any(
        k in nm for k in ("中学", "小学", "学校", "大学", "学院", "校区", "医院", "卫生")
    ):
        return {
            "archetype": "academic_campus",
            "facadeMaterial": "mat_facade_brick_academic",
            "roofMaterial": "mat_concrete_architectural",
            "roofShape": "cornice_parapet",
            "rationale": "Academic / medical campus -> terracotta brick & pale stone horizontal spandrel banding",
        }

    # 6. Metro Depots, Logistics Warehouses & Smart Manufacturing Plants
    if bt in ("industrial", "warehouse", "train_station", "transportation") or any(
        k in nm for k in ("检修库", "运用库", "车库", "洗车", "货站", "钢构", "电机", "物资", "厂")
    ):
        return {
            "archetype": "industrial_depot",
            "facadeMaterial": "mat_facade_industrial_metal",
            "roofMaterial": "mat_metal_anodized_silver",
            "roofShape": "low_gable_metal",
            "rationale": "Industrial / rail depot -> corrugated silver-blue metal siding + standing-seam metal roof",
        }

    # 7. Shopping Malls & Commercial Plazas
    if bt in ("retail", "mall", "supermarket") or any(k in nm for k in ("万象汇", "购物中心", "商场", "MALL", "印象城", "宝龙", "银泰", "广场", "商城")):
        return {
            "archetype": "commercial_mall",
            "facadeMaterial": "mat_facade_office_stone",
            "podiumMaterial": "mat_facade_retail_podium",
            "roofMaterial": "mat_concrete_architectural",
            "roofShape": "skylight_atrium",
            "rationale": "Urban shopping mall -> full-perimeter retail storefront arcade + stone/glass upper levels",
        }

    # 8. Residential Apartment Communities
    if bt in ("apartments", "residential", "dormitory") or any(
        k in nm for k in ("花苑", "花园", "公寓", "小区", "郡", "府", "邸", "雅苑", "佳苑", "新村")
    ):
        return {
            "archetype": "residential_balcony_tower",
            "facadeMaterial": "mat_facade_residential_balcony",
            "roofMaterial": "mat_concrete_architectural",
            "roofShape": "parapet_penthouse",
            "rationale": "Chinese urban residential community -> recessed glazed balconies & warm evening occupancy",
        }

    # Default modern commercial tower
    return {
        "archetype": "modern_curtain_tower",
        "facadeMaterial": "mat_glass_curtain_sky" if height_m >= 90 else "mat_glass_curtain_teal",
        "roofMaterial": "mat_concrete_architectural",
        "roofShape": "illuminated_crown" if height_m >= 90 else "stepped_parapet",
        "rationale": "Modern urban high-rise -> Low-E sky/teal glass curtain wall",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scout photo/street-view references & generate PBR style overrides.")
    parser.add_argument("--region-dir", default="asia/china/zhejiang/hangzhou/xiaoshan", help="Target region directory")
    parser.add_argument("--osm-zip", default="", help="Optional OSM zip archive to generate bulk named-building overrides")
    parser.add_argument("--online", action="store_true", help="Query live Wikimedia Commons & Mapillary APIs for top landmarks")
    parser.add_argument("--landmark-id", action="append", default=[], help="Limit to one or more specified landmark IDs")
    args = parser.parse_args()

    region_dir = Path(args.region_dir).resolve()
    ref_dir = region_dir / "building" / "references"
    ref_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    manifest = json.loads((region_dir / "manifest.json").read_text(encoding="utf-8"))
    bounds = manifest["bounds"]

    review_path = ref_dir / "reviewed.json"
    review = json.loads(review_path.read_text(encoding="utf-8")) if review_path.exists() else {}
    # 1. Scout landmarks + online Wikimedia Commons / Street-View vantages
    reg_path = region_dir / "landmarks" / "registry.json"
    scouted_landmarks: List[dict] = []
    if reg_path.exists():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        for lm in reg.get("landmarks", []):
            if args.landmark_id and lm["id"] not in args.landmark_id:
                continue
            lon, lat = float(lm["lon"]), float(lm["lat"])
            q_str = f"{lm['name']} {lm.get('nameEn', '')}".strip()
            views = review.get("landmarkViews", {}).get(lm["id"])
            if views:
                # Keep reviewed photos instead of unvetted proximity search results.
                photos = [review["photos"][view] for view in views
                          if recent_reference(review["photos"][view], now.date())]
            else:
                photos = []
            if not photos and args.online:
                photos = search_wikimedia_commons(lon, lat, q_str, radius_m=1500, limit=4)
            sv = build_streetview_vantages(lon, lat)
            scouted_landmarks.append(
                {
                    "id": lm["id"],
                    "name": lm["name"],
                    "nameEn": lm.get("nameEn", ""),
                    "lon": lon,
                    "lat": lat,
                    "wikimediaCommonsPhotos": photos,
                    "streetViewScout": sv,
                }
            )
            print(f"  ✓ Scouted landmark {lm['id']:24s} -> {len(photos)} open Wikimedia photo(s) + 4 street-view vantages")

    # 2. If OSM archive is provided, classify all named / notable buildings into `style-overrides.json`!
    overrides: Dict[str, dict] = {}
    archetype_counts: Dict[str, int] = {}
    if args.osm_zip and Path(args.osm_zip).exists():
        with zipfile.ZipFile(args.osm_zip) as zf:
            hit = next((n for n in zf.namelist() if n.endswith("/building.geojson")), None)
            feats = json.loads(zf.read(hit))["features"] if hit else []

        for f in feats:
            pr = f.get("properties") or {}
            g = f.get("geometry") or {}
            coords = g["coordinates"][0] if g.get("type") == "Polygon" else (g["coordinates"][0][0] if g.get("type") == "MultiPolygon" else [])
            if not coords:
                continue
            clon = sum(c[0] for c in coords) / len(coords)
            clat = sum(c[1] for c in coords) / len(coords)
            if not (bounds[0] <= clon <= bounds[2] and bounds[1] <= clat <= bounds[3]):
                continue
            raw_id = str(pr.get("osm_id") or pr.get("id") or f.get("id") or "").split("/")[-1]
            nm = str(pr.get("name") or "").strip()
            bt = str(pr.get("building") or "yes").lower()
            am = str(pr.get("amenity") or "")
            tr = str(pr.get("tourism") or "")
            h_parts = str(pr.get("height") or "").split()
            h_raw = h_parts[0] if h_parts else ""
            try:
                h_val = float(h_raw)
            except ValueError:
                h_val = 0.0

            verified = review.get("overrides", {}).get(raw_id)
            if verified or nm or bt != "yes" or am or tr or h_val >= 80.0:
                style = infer_canonical_style_from_cues(nm, bt, am, tr, h_val, clat)
                # A bank name indicates a use, not necessarily a gold finish.
                if style["archetype"] == "financial_gold_tower" and review.get("financialGlass"):
                    style.update(archetype="modern_curtain_tower", facadeMaterial=review["financialGlass"],
                                 roofMaterial="mat_metal_anodized_silver",
                                 rationale="District skyline palette inferred from river and aerial views.")
                if verified:
                    style = {**verified, "rationale": review["photos"][verified["reference"]]["observation"]}
                overrides[raw_id] = {
                    "osmId": raw_id,
                    "name": nm,
                    **style,
                }
    for style in overrides.values():
        arch = style["archetype"]
        archetype_counts[arch] = archetype_counts.get(arch, 0) + 1

    overrides_payload = {
        "schemaVersion": "theworld.building-style-overrides/v1",
        "regionId": manifest["id"],
        "generatedAt": now_iso,
        "summary": {
            "totalOverrides": len(overrides),
            "byArchetype": archetype_counts,
        },
        "overrides": overrides,
    }
    (ref_dir / "style-overrides.json").write_text(
        json.dumps(overrides_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    scout_report = {
        "schemaVersion": "theworld.building-references/v1",
        "regionId": manifest["id"],
        "scoutedAt": now_iso,
        "captureDateCutoff": two_year_cutoff(now.date()).isoformat(),
        "landmarks": scouted_landmarks,
    }
    (ref_dir / "scouted-references.json").write_text(
        json.dumps(scout_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"✓ Wrote {ref_dir / 'style-overrides.json'} ({len(overrides)} building style mappings across {len(archetype_counts)} archetypes)"
    )


if __name__ == "__main__":
    main()
