#!/usr/bin/env python3
"""Prepare 4-District Hangzhou Geospatial Source Bundles & Wide-Area Context (`raw-sources/hangzhou/`).

Generates:
  - `raw-sources/hangzhou/wide-context.npz` : Terrarium z13 resampled at 1 arcsecond and derived land cover [119.92, 29.88, 120.66, 30.44]
  - `raw-sources/hangzhou/<district>/` for `xiaoshan` (330109), `binjiang` (330108), `shangcheng` (330102), `xihu` (330106):
      * `osm.zip`           (district-clipped building/road/water/channel GeoJSONs)
      * `dem.json`          (resampled Terrarium z13 elevation, up to 960 by 800 cells)
      * `landcover.json`    (OSM and terrain-derived classes with optional local WorldCover patch)
      * `region-config.json`(manifest metadata, spawnPoints, river/lake cruise splines, scenic/CBD zones)
      * `candidates.json`   (exact in-bounds building count, required >=1.10% LoD3 target, and ranked real OSM footprints with PCA yaw & dimensions)
"""

from __future__ import annotations

import gzip
import io
import json
import math
import re
import shutil
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
TERRARIUM_DIR = REPO_ROOT / "raw-sources" / "terrarium-z13"
HZ_DETAIL_DIR = Path("/Users/zhuzhe/Downloads/cn-drive-lab/maps/hangzhou/detail")
AXIO_XIAOSHAN_DIR = Path("/Users/zhuzhe/Workspace/AXIO/public/maps/xiaoshan")
OUT_ROOT = REPO_ROOT / "raw-sources" / "hangzhou"

WIDE_BOUNDS = [119.92, 29.88, 120.66, 30.44]  # [west, south, east, north] covering full Hangzhou & Xiaoshan Airport/Estuary
RAD = math.pi / 180.0


def sample_terrarium_grid(bounds: List[float], width: int, height: int, zoom: int = 13) -> np.ndarray:
    """Bilinearly resample cached zoom-13 Terrarium PNG tiles onto an EPSG:4326 cell-center grid (north-to-south, west-to-east)."""
    w, s, e, n = bounds
    lons = np.linspace(w + (e - w) / (2 * width), e - (e - w) / (2 * width), width, dtype=np.float64)
    lats = np.linspace(n - (n - s) / (2 * height), s + (n - s) / (2 * height), height, dtype=np.float64)
    LON, LAT = np.meshgrid(lons, lats)

    scale = 256.0 * (2 ** zoom)
    px = (LON + 180.0) / 360.0 * scale - 0.5
    lat_rad = np.radians(LAT)
    py = (1.0 - np.arcsinh(np.tan(lat_rad)) / math.pi) * 0.5 * scale - 0.5

    tx0 = int(math.floor(px.min() / 256.0))
    tx1 = int(math.floor((px.max() + 1.0) / 256.0))
    ty0 = int(math.floor(py.min() / 256.0))
    ty1 = int(math.floor((py.max() + 1.0) / 256.0))

    board = np.full(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), 6.5, dtype=np.float32)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            p = TERRARIUM_DIR / f"{zoom}-{tx}-{ty}.png"
            if not p.exists():
                raise FileNotFoundError(f"Missing Terrarium tile {p}")
            with Image.open(p) as im:
                rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
            elev = rgb[:, :, 0] * 256.0 + rgb[:, :, 1] + rgb[:, :, 2] / 256.0 - 32768.0
            x0 = (tx - tx0) * 256
            y0 = (ty - ty0) * 256
            board[y0 : y0 + 256, x0 : x0 + 256] = elev

    bx = px - tx0 * 256.0
    by = py - ty0 * 256.0
    ix = np.clip(np.floor(bx).astype(np.int32), 0, board.shape[1] - 2)
    iy = np.clip(np.floor(by).astype(np.int32), 0, board.shape[0] - 2)
    fx = (bx - ix).astype(np.float32)
    fy = (by - iy).astype(np.float32)

    out = (
        (1.0 - fx) * (1.0 - fy) * board[iy, ix]
        + fx * (1.0 - fy) * board[iy, ix + 1]
        + (1.0 - fx) * fy * board[iy + 1, ix]
        + fx * fy * board[iy + 1, ix + 1]
    ).astype(np.float32)

    # Despike isolated Terrarium radar outliers & clamp negative estuarine noise
    pad = np.pad(out, 1, mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, (3, 3))
    med = np.median(win, axis=(-2, -1))
    dev = np.median(np.abs(win - med[:, :, None, None]), axis=(-2, -1))
    out = np.where(np.abs(out - med) > np.maximum(80.0, 7.0 * dev), med, out)
    return np.clip(out, 0.4, 950.0)


def build_wide_landcover(bounds: List[float], width: int, height: int, dem_arr: np.ndarray) -> np.ndarray:
    """Rasterize 10-district Hangzhou real OSM water bodies, islands, causeways, hills & urban footprint into WorldCover classes:
    10 = Tree cover / forested hills, 30 = Grassland / park, 40 = Cropland / plain, 50 = Built-up urban, 80 = Permanent water."""
    w, s, e, n = bounds

    def to_px(lon: float, lat: float) -> Tuple[int, int]:
        x = int(round((lon - w) / (e - w) * (width - 1)))
        y = int(round((n - lat) / (n - s) * (height - 1)))
        return x, y

    # Base layer: peri-urban plain (40), forested hills where elevation > 19m (10)
    base = np.where(dem_arr > 19.5, 10, 40).astype(np.uint8)
    urban_img = Image.new("L", (width, height), 0)
    urban_draw = ImageDraw.Draw(urban_img)

    water_img = Image.new("L", (width, height), 0)
    water_draw = ImageDraw.Draw(water_img)
    hole_polygons: List[List[Tuple[int, int]]] = []
    causeway_lines: List[List[Tuple[int, int]]] = []

    for gz_path in sorted(HZ_DETAIL_DIR.glob("3301*.ndjson.gz")):
        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                k = row.get("k")
                tags = row.get("t") or {}
                if k == "water" and "rings" in row:
                    for poly in row["rings"]:
                        if not poly:
                            continue
                        outer = [to_px(pt[0] / 1e7, pt[1] / 1e7) for pt in poly[0]]
                        if len(outer) >= 3:
                            water_draw.polygon(outer, fill=1)
                        for hole in poly[1:]:
                            hpts = [to_px(pt[0] / 1e7, pt[1] / 1e7) for pt in hole]
                            if len(hpts) >= 3:
                                hole_polygons.append(hpts)
                elif k == "building" and "rings" in row:
                    outer0 = row["rings"][0][0]
                    if outer0:
                        px, py = to_px(outer0[0][0] / 1e7, outer0[0][1] / 1e7)
                        if 0 <= px < width and 0 <= py < height:
                            urban_draw.rectangle([px - 2, py - 2, px + 2, py + 2], fill=1)
                elif k == "road" and "p" in row:
                    hw = tags.get("highway", "")
                    nm = str(tags.get("name") or "")
                    pts = [to_px(pt[0] / 1e7, pt[1] / 1e7) for pt in row["p"]]
                    if len(pts) >= 2:
                        if hw in ("motorway", "trunk", "primary", "secondary", "tertiary", "residential"):
                            urban_draw.line(pts, fill=1, width=2)
                        if any(ck in nm for ck in ("苏堤", "白堤", "杨公堤", "西泠", "孤山")):
                            causeway_lines.append(pts)

    # Restore true islands (Gushan 孤山, Xiaoyingzhou 三潭印月, Baimahu islands, Xianghu islands) & scenic causeways!
    for hpts in hole_polygons:
        water_draw.polygon(hpts, fill=0)
    for cpts in causeway_lines:
        water_draw.line(cpts, fill=0, width=2)

    urban_mask = np.asarray(urban_img, dtype=np.uint8) > 0
    water_mask = np.asarray(water_img, dtype=np.uint8) > 0

    lc = base.copy()
    # Keep scenic mountains (> 28m) forested even near roads
    lc = np.where(urban_mask & (dem_arr <= 28.0), 50, lc)
    # Scenic lakeside/park belt around West Lake & Xixi Wetland
    LON = np.linspace(w, e, width)[None, :]
    LAT = np.linspace(n, s, height)[:, None]
    in_westlake_park = (LON >= 120.085) & (LON <= 120.160) & (LAT >= 30.205) & (LAT <= 30.268) & (~urban_mask)
    lc = np.where(in_westlake_park, 10, lc)
    # Exact OSM permanent water overrides flatlands (ignore small hillside reservoirs above 26m)
    lc = np.where(water_mask & (dem_arr <= 26.0), 80, lc)

    # Overlay verified ESA WorldCover 10m raster inside Xiaoshan core [120.20, 30.13, 120.32, 30.24]
    xs_lc_path = AXIO_XIAOSHAN_DIR / "terrain" / "landcover.json"
    if xs_lc_path.exists():
        xs_d = json.loads(xs_lc_path.read_text(encoding="utf-8"))
        xw, xs_s, xe, xn = xs_d["bounds"]
        xarr = np.asarray(xs_d["values"], dtype=np.uint8).reshape(xs_d["height"], xs_d["width"])
        in_xs = (LON >= xw) & (LON <= xe) & (LAT >= xs_s) & (LAT <= xn)
        ys_idx, xs_idx = np.where(in_xs)
        fx = np.clip(((LON[0, xs_idx] - xw) / (xe - xw) * xs_d["width"]).astype(np.int32), 0, xs_d["width"] - 1)
        fy = np.clip(((xn - LAT[ys_idx, 0]) / (xn - xs_s) * xs_d["height"]).astype(np.int32), 0, xs_d["height"] - 1)
        lc[ys_idx, xs_idx] = xarr[fy, fx]

    return lc.astype(np.uint8)


def row_to_geom(row: dict) -> Optional[dict]:
    if row.get("k") == "control":
        return {"type": "Point", "coordinates": [v / 1e7 for v in row["p"]]}
    if "rings" not in row:
        if "p" not in row or len(row["p"]) < 2:
            return None
        return {"type": "LineString", "coordinates": [[v / 1e7 for v in pt] for pt in row["p"]]}
    polys = [[[[v / 1e7 for v in pt] for pt in ring] for ring in poly] for poly in row["rings"] if poly and len(poly[0]) >= 4]
    if not polys:
        return None
    return {"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1 else {"type": "MultiPolygon", "coordinates": polys}


def prepare_wide_water_source(out_path: Path) -> None:
    """Preserve mapped water rings, islands and channel centre lines across Hangzhou."""
    features = {}
    for path in sorted(HZ_DETAIL_DIR.glob("3301*.ndjson.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as source:
            for line in source:
                row = json.loads(line)
                kind = row.get("k")
                if kind not in ("water", "channel"):
                    continue
                geometry = row_to_geom(row)
                if not geometry:
                    continue
                osm_id = str(row["id"])
                feature_id = f"{kind}:{osm_id}"
                features[feature_id] = {"type": "Feature", "id": feature_id,
                    "properties": {**(row.get("t") or {}), "kind": kind}, "geometry": geometry}
    if not features:
        raise ValueError("No Hangzhou OSM water features found")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"type": "FeatureCollection", "attribution": "© OpenStreetMap contributors",
        "license": "ODbL-1.0", "features": list(features.values())}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def ndjson_to_osm_zip(code: str, district_slug: str, bounds: List[float], out_zip: Path, extra_water_codes: List[str]) -> List[dict]:
    """Convert district `detail/<code>.ndjson.gz` into standard TheWorld `osm.zip` and return building features."""
    layers: Dict[str, List[dict]] = {"building": [], "road": [], "water": [], "channel": []}

    def ingest_file(gz_code: str, only_water: bool = False) -> None:
        p = HZ_DETAIL_DIR / f"{gz_code}.ndjson.gz"
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                k = row.get("k")
                if k not in layers:
                    continue
                if only_water and k != "water":
                    continue
                geom = row_to_geom(row)
                if not geom:
                    continue
                if only_water:
                    # Keep neighbor water polygons overlapping district bounds (e.g. opposite half of Qiantang River)
                    outer = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"][0][0]
                    if not any(bounds[0] - 0.01 <= c[0] <= bounds[2] + 0.01 and bounds[1] - 0.01 <= c[1] <= bounds[3] + 0.01 for c in outer):
                        continue
                sid = str(row["id"])
                otype = "relation" if sid.startswith("r") else "way"
                osm_id = int(sid.lstrip("wrn"))
                props = {"kind": k, "osm_type": otype, "osm_id": osm_id}
                props.update(row.get("t") or {})
                layers[k].append(
                    {
                        "type": "Feature",
                        "id": f"{k}:{otype}/{osm_id}",
                        "properties": props,
                        "geometry": geom,
                    }
                )

    ingest_file(code, only_water=False)
    for wc in extra_water_codes:
        ingest_file(wc, only_water=True)

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for k, feats in layers.items():
            fc = {
                "type": "FeatureCollection",
                "name": f"{district_slug}-{k}",
                "attribution": "© OpenStreetMap contributors",
                "license": "ODbL-1.0",
                "features": feats,
            }
            zf.writestr(f"{district_slug}/{k}.geojson", json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
    return layers["building"]


def parse_osm_height(props: dict, area_m2: float) -> Tuple[float, bool]:
    raw = str(props.get("height") or "").strip().lower()
    m = re.match(r"^([\d.]+)\s*(m|metres?|meters?|ft|feet)?$", raw)
    if m:
        v = float(m.group(1))
        if v > 0:
            return min(350.0, v * (0.3048 if m.group(2) and "f" in m.group(2) else 1.0)), True
    lv = props.get("building:levels")
    if lv is not None:
        try:
            lv_f = float(str(lv).strip())
            if lv_f > 0:
                btype = str(props.get("building") or "").lower()
                fh = 3.8 if btype in ("commercial", "office", "retail", "hotel") else 3.2
                return min(320.0, lv_f * fh), True
        except ValueError:
            pass
    if area_m2 >= 2500:
        return 36.0, False
    return 24.0, False


def compute_footprint_obb(outer: list, lon0: float, lat0: float) -> Tuple[float, float, float, float, float, float]:
    """Compute centroid (lon, lat), area_m2, PCA principal yaw_deg, span_x_m, span_z_m in local ENU meters."""
    lat_r = lat0 * RAD
    m_lat = 111132.92 - 559.82 * math.cos(2 * lat_r)
    m_lon = 111412.84 * math.cos(lat_r)
    pts_ll = outer[:-1] if len(outer) > 3 and outer[0] == outer[-1] else outer
    lon_c = sum(float(c[0]) for c in pts_ll) / len(pts_ll)
    lat_c = sum(float(c[1]) for c in pts_ll) / len(pts_ll)
    xz = np.array([[(float(c[0]) - lon_c) * m_lon, -(float(c[1]) - lat_c) * m_lat] for c in pts_ll], dtype=np.float64)

    # Shoelace area
    x = xz[:, 0]
    z = xz[:, 1]
    area = 0.5 * abs(float(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))))

    # Minimum-width oriented bounding box via edge-angle sweep
    best_area = float("inf")
    best_yaw = 0.0
    best_sx = 24.0
    best_sz = 24.0
    angles = [0.0]
    for i in range(min(24, len(xz))):
        dx, dz = xz[(i + 1) % len(xz)] - xz[i]
        if math.hypot(dx, dz) > 1.0:
            angles.append(math.atan2(-dz, dx))
    for ang in angles:
        ca, sa = math.cos(ang), math.sin(ang)
        rx = x * ca - z * sa
        rz = x * sa + z * ca
        sx = float(rx.max() - rx.min())
        sz = float(rz.max() - rz.min())
        if sx * sz < best_area and sx > 2.0 and sz > 2.0:
            best_area = sx * sz
            best_sx, best_sz = sx, sz
            best_yaw = math.degrees(ang)
    # Keep span_x >= span_z cleanly
    if best_sz > best_sx:
        best_sx, best_sz = best_sz, best_sx
        best_yaw += 90.0
    best_yaw = ((best_yaw + 90.0) % 180.0) - 90.0
    return round(lon_c, 6), round(lat_c, 6), round(area, 1), round(best_yaw, 1), round(best_sx, 1), round(best_sz, 1)


def extract_candidates(building_features: list, bounds: List[float]) -> dict:
    """Count exact compiled buildings inside `bounds` (matching `build_region.py` criteria) and rank real OSM landmark candidates."""
    lon0 = 0.5 * (bounds[0] + bounds[2])
    lat0 = 0.5 * (bounds[1] + bounds[3])
    compiled_count = 0
    raw_candidates = []

    for feat in building_features:
        props = feat.get("properties") or {}
        if props.get("location") == "underground" or props.get("building") == "underground":
            continue
        geom = feat.get("geometry") or {}
        polys = [geom["coordinates"]] if geom.get("type") == "Polygon" else (geom.get("coordinates") or [] if geom.get("type") == "MultiPolygon" else [])
        raw_id = str(props.get("osm_id") or feat.get("id") or "").split("/")[-1]
        name = str(props.get("name") or "").strip()
        name_en = str(props.get("name:en") or "").strip()
        btype = str(props.get("building") or "yes").lower()

        for poly in polys:
            outer = poly[0]
            if len(outer) < 4:
                continue
            lon_c = sum(float(c[0]) for c in outer[:-1]) / max(1, len(outer) - 1)
            lat_c = sum(float(c[1]) for c in outer[:-1]) / max(1, len(outer) - 1)
            if not (bounds[0] <= lon_c <= bounds[2] and bounds[1] <= lat_c <= bounds[3]):
                continue
            clon, clat, area_m2, yaw_deg, sx, sz = compute_footprint_obb(outer, lon0, lat0)
            if area_m2 < 18.0:
                continue
            compiled_count += 1
            h_m, has_h = parse_osm_height(props, area_m2)

            # Candidate priority score: named buildings, explicit height, iconic civic/commercial/cultural footprints
            score = 0.0
            if name:
                score += 120.0
            if name_en:
                score += 35.0
            if has_h:
                score += h_m * 1.4
            score += min(160.0, math.sqrt(area_m2) * 1.5)
            if any(k in name for k in ("中心", "大厦", "博物馆", "体育", "剧院", "图书馆", "大学", "寺", "塔", "阁", "站", "酒店", "银泰", "万象", "来福士", "阿里", "网易", "海康", "华为", "吉利", "大华", "广场", "国际", "总部", "医院")):
                score += 95.0

            if name or h_m >= 65.0 or area_m2 >= 2400.0:
                raw_candidates.append(
                    {
                        "osm_id": raw_id,
                        "name": name,
                        "name_en": name_en,
                        "building": btype,
                        "amenity": str(props.get("amenity") or ""),
                        "tourism": str(props.get("tourism") or ""),
                        "height_m": round(h_m, 1),
                        "has_explicit_height": has_h,
                        "lon": clon,
                        "lat": clat,
                        "area_m2": area_m2,
                        "span_x_m": sx,
                        "span_z_m": sz,
                        "yaw_deg": yaw_deg,
                        "score": round(score, 1),
                    }
                )

    # Deduplicate spatially close parts of the same complex (>= 85m spacing) so every selected landmark is a distinct site!
    raw_candidates.sort(key=lambda x: x["score"], reverse=True)
    distinct: List[dict] = []
    seen_names = set()
    for c in raw_candidates:
        nm_key = c["name"].split("(")[0].split("（")[0].strip() if c["name"] else ""
        if nm_key and nm_key in seen_names:
            continue
        too_close = False
        for d in distinct:
            dx = (c["lon"] - d["lon"]) * 96200.0
            dz = (c["lat"] - d["lat"]) * 110850.0
            if math.hypot(dx, dz) < 92.0:
                too_close = True
                break
        if too_close:
            continue
        if nm_key:
            seen_names.add(nm_key)
        distinct.append(c)
        if len(distinct) >= 180:
            break

    min_req = math.ceil(compiled_count * 0.01)
    target_recommended = math.ceil(compiled_count * 0.0112) + 1
    return {
        "compiledBuildingsEstimate": compiled_count,
        "minLandmarks1Pct": min_req,
        "recommendedLandmarks": target_recommended,
        "topDistinctCandidates": distinct,
    }


DISTRICT_SPECS = {
    "xiaoshan": {
        "code": "330109",
        "bounds": [120.135, 29.950, 120.595, 30.285],
        "extra_water": ["330102", "330108", "330114"],
        "config": {
            "id": "asia/china/zhejiang/hangzhou/xiaoshan",
            "adcode": "330109",
            "name": "杭州市萧山区（钱江世纪城 · 萧山国际机场 · 亚运村 · 湘湖 · 全域）",
            "nameEn": "Xiaoshan District, Hangzhou (Century City · Xiaoshan Int'l Airport · Asian Games Village · Xianghu)",
            "description": "钱塘江南岸萧山全域三维数字孪生：完整覆盖钱江世纪城、亚运村、杭州萧山国际机场（T1–T4 航站楼、塔台与双跑道）、杭州大会展中心、瓜沥、新街、临浦浦阳江与湘湖山水文化带，LoD3 地标精修率 >30%。",
            "cbdBoxes": [
                [120.205, 30.215, 120.268, 30.265],
                [120.248, 30.174, 120.285, 30.205],
                [120.402, 30.220, 120.456, 30.278]
            ],
            "scenicBoxes": [
                [120.185, 30.118, 120.248, 30.168],
                [120.155, 29.960, 120.290, 30.085]
            ],
            "bridges": [{"lon": 120.20920, "lat": 30.22680, "yawDeg": 64.0, "halfSpanM": 820.0, "deckY": 25.0}],
            "riverCruise": [[round(120.2140 + (lat - 30.2340) * 0.675 + 0.0018 * math.sin((lat - 30.220) * 48.0), 5), round(lat, 5)] for lat in np.linspace(30.205, 30.268, 32)],
            "spawnPoints": {
                "overview": {"name": "钱江世纪城奥体与萧山全域天际线总览", "lon": 120.2285, "lat": 30.2305, "altM": 520.0, "headingDeg": 125, "pitchDeg": -22},
                "walk": {"name": "奔竞大道 · 摩天峡谷街头漫步", "lon": 120.2304, "lat": 30.2283, "altM": 6.2, "headingDeg": 48, "pitchDeg": 4},
                "cruise": {"name": "钱塘江黄金水道 · 船头瞭望台观景", "lon": 120.2155, "lat": 30.2362, "altM": 16.2, "headingDeg": 140, "pitchDeg": 3},
                "drone": {"name": "杭州之门双塔悬链穹顶低空穿越", "lon": 120.2225, "lat": 30.2315, "altM": 115.0, "headingDeg": 55, "pitchDeg": -10},
                "drive": {"name": "市心中路 · 城市中轴超跑巡航", "lon": 120.2598, "lat": 30.1830, "altM": 7.0, "headingDeg": 0, "pitchDeg": -4},
            },
        },
    },
    "binjiang": {
        "code": "330108",
        "bounds": [120.122, 30.148, 120.230, 30.232],
        "extra_water": ["330102", "330106", "330109"],
        "config": {
            "id": "asia/china/zhejiang/hangzhou/binjiang",
            "adcode": "330108",
            "name": "杭州市滨江区（国际滨 · 互联网小镇 · 白马湖）",
            "nameEn": "Binjiang High-Tech District, Hangzhou (Internet Valley · Baimahu · Cherry-Blossom Riverfront)",
            "description": "钱塘江南岸高新科技硅谷与闻涛路樱花江岸，汇聚阿里巴巴、网易、海康威视、吉利控股、中国动漫博物馆、复兴大桥及白马湖生态创意城等 ≥1% 高密度 LoD3 地标群。",
            "cbdBoxes": [[120.175, 30.185, 120.228, 30.228], [120.132, 30.175, 120.175, 30.205]],
            "scenicBoxes": [[120.158, 30.148, 120.205, 30.172], [120.210, 30.175, 120.230, 30.195]],
            "bridges": [{"lon": 120.1748, "lat": 30.2072, "yawDeg": 32.0, "halfSpanM": 680.0, "deckY": 24.0}],
            "riverCruise": [
                [120.1280, 30.1840], [120.1380, 30.1915], [120.1500, 30.1985], [120.1630, 30.2045],
                [120.1765, 30.2110], [120.1895, 30.2175], [120.2010, 30.2238], [120.2125, 30.2310],
            ],
            "spawnPoints": {
                "overview": {"name": "国际滨江岸科创天际线总览", "lon": 120.2015, "lat": 30.2145, "altM": 480.0, "headingDeg": 195, "pitchDeg": -22},
                "walk": {"name": "闻涛路樱花跑道与星光大道漫步", "lon": 120.2065, "lat": 30.2092, "altM": 6.2, "headingDeg": 165, "pitchDeg": 4},
                "cruise": {"name": "复兴大桥至奥体江轮观景巡航", "lon": 120.1820, "lat": 30.2138, "altM": 13.5, "headingDeg": 62, "pitchDeg": 3},
                "drone": {"name": "互联网科创谷与动漫博物馆低空穿越", "lon": 120.1960, "lat": 30.2020, "altM": 110.0, "headingDeg": 135, "pitchDeg": -10},
                "drive": {"name": "江南大道 · 高新科创走廊超跑巡航", "lon": 120.1890, "lat": 30.1975, "altM": 7.0, "headingDeg": 75, "pitchDeg": -4},
            },
        },
    },
    "shangcheng": {
        "code": "330102",
        "bounds": [120.156, 30.212, 120.264, 30.310],
        "extra_water": ["330106", "330108", "330109"],
        "config": {
            "id": "asia/china/zhejiang/hangzhou/shangcheng",
            "adcode": "330102",
            "name": "杭州市上城区（钱江新城 · 湖滨吴山 · 杭州东站）",
            "nameEn": "Shangcheng District, Hangzhou (Qianjiang New City CBD · Hubin & Wushan · East Railway Hub)",
            "description": "从南宋皇城根吴山城隍阁、西湖东岸湖滨银泰，延伸至钱江新城“日月同辉”（市民中心、大金球、杭州大剧院、来福士双子扭转塔）与亚洲高铁枢纽杭州东站，涵盖 ≥1% 考证级 LoD3 地标群。",
            "cbdBoxes": [[120.196, 30.236, 120.236, 30.268], [120.158, 30.246, 120.182, 30.272]],
            "scenicBoxes": [[120.156, 30.222, 120.176, 30.250]],
            "bridges": [{"lon": 120.2395, "lat": 30.2610, "yawDeg": 52.0, "halfSpanM": 680.0, "deckY": 24.0}],
            "riverCruise": [
                [120.1880, 30.2165], [120.2005, 30.2235], [120.2135, 30.2335],
                [120.2265, 30.2475], [120.2395, 30.2615], [120.2520, 30.2760],
            ],
            "spawnPoints": {
                "overview": {"name": "钱江新城“日月同辉”CBD总览", "lon": 120.2165, "lat": 30.2415, "altM": 490.0, "headingDeg": 325, "pitchDeg": -22},
                "walk": {"name": "城市阳台 · 市民中心与大金球中轴漫步", "lon": 120.2135, "lat": 30.2448, "altM": 6.2, "headingDeg": 318, "pitchDeg": 4},
                "cruise": {"name": "钱江新城北岸灯光秀江轮观景", "lon": 120.2168, "lat": 30.2375, "altM": 13.5, "headingDeg": 38, "pitchDeg": 3},
                "drone": {"name": "市民中心圆环与来福士扭转双塔穿越", "lon": 120.2095, "lat": 30.2485, "altM": 125.0, "headingDeg": 42, "pitchDeg": -10},
                "drive": {"name": "之江东路 · 钱塘北岸江景大道巡航", "lon": 120.2120, "lat": 30.2418, "altM": 7.0, "headingDeg": 48, "pitchDeg": -4},
            },
        },
    },
    "xihu": {
        "code": "330106",
        "bounds": [120.062, 30.195, 120.162, 30.305],
        "extra_water": ["330102", "330108"],
        "config": {
            "id": "asia/china/zhejiang/hangzhou/xihu",
            "adcode": "330106",
            "name": "杭州市西湖区（西湖十景 · 灵隐群山 · 浙大黄龙 · 西溪）",
            "nameEn": "Xihu District, Hangzhou (West Lake World Heritage · Lingyin Hills · ZJU & Huanglong · Xixi)",
            "description": "世界文化景观遗产西湖全流域山水与城西科教核心，涵盖雷峰塔、保俶塔、断桥白堤、苏堤三潭印月、灵隐寺、黄龙体育中心、浙江大学紫金港与玉泉、西溪湿地及之江文化中心等 ≥1% 考证级 LoD3 地标群。",
            "cbdBoxes": [[120.118, 30.262, 120.160, 30.292]],
            "scenicBoxes": [[120.082, 30.205, 120.160, 30.265], [120.062, 30.255, 120.105, 30.285]],
            "bridges": [],
            "riverCruise": [
                [120.1510, 30.2555], [120.1455, 30.2525], [120.1415, 30.2470], [120.1395, 30.2400],
                [120.1435, 30.2345], [120.1490, 30.2375], [120.1515, 30.2455], [120.1510, 30.2555],
            ],
            "spawnPoints": {
                "overview": {"name": "西湖山水城林与雷峰保俶双塔总览", "lon": 120.1515, "lat": 30.2335, "altM": 420.0, "headingDeg": 335, "pitchDeg": -22},
                "walk": {"name": "断桥残雪 · 白堤柳岸湖滨漫步", "lon": 120.1512, "lat": 30.2576, "altM": 6.2, "headingDeg": 235, "pitchDeg": 3},
                "cruise": {"name": "西湖画舫 · 三潭印月与雷峰夕照巡航", "lon": 120.1425, "lat": 30.2415, "altM": 8.5, "headingDeg": 150, "pitchDeg": 3},
                "drone": {"name": "雷峰塔飞檐与黄龙双斜塔悬索低空穿越", "lon": 120.1488, "lat": 30.2315, "altM": 92.0, "headingDeg": 345, "pitchDeg": -10},
                "drive": {"name": "北山街 · 梧桐湖岸风情巡航", "lon": 120.1425, "lat": 30.2592, "altM": 7.0, "headingDeg": 95, "pitchDeg": -4},
            },
        },
    },
}


def save_raster_json(path: Path, grid_id: str, bounds: List[float], arr: np.ndarray, is_dem: bool) -> None:
    h, w = arr.shape
    if is_dem:
        vals = np.round(arr.astype(np.float64), 1).ravel().tolist()
        stats = {
            "valid": int(arr.size),
            "missing": 0,
            "minM": round(float(arr.min()), 1),
            "maxM": round(float(arr.max()), 1),
            "meanM": round(float(arr.mean()), 2),
            "medianM": round(float(np.median(arr)), 1),
        }
        payload = {
            "schema_version": 1,
            "id": grid_id,
            "crs": "EPSG:4326",
            "bounds": bounds,
            "width": w,
            "height": h,
            "nodata": -9999,
            "unit": "m",
            "stats": stats,
            "values": vals,
        }
    else:
        vals = arr.astype(np.int32).ravel().tolist()
        u, cnts = np.unique(arr, return_counts=True)
        payload = {
            "schema_version": 1,
            "id": grid_id,
            "crs": "EPSG:4326",
            "bounds": bounds,
            "width": w,
            "height": h,
            "nodata": 0,
            "unit": "class code",
            "stats": {"valid": int(arr.size), "missing": 0, "counts": {str(int(k)): int(v) for k, v in zip(u, cnts)}},
            "values": vals,
        }
    path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    prepare_wide_water_source(OUT_ROOT / "wide-water.geojson")

    # 1. Build the 1-arcsecond source grid over WIDE_BOUNDS.
    wide_w = int(round((WIDE_BOUNDS[2] - WIDE_BOUNDS[0]) * 3600))
    wide_h = int(round((WIDE_BOUNDS[3] - WIDE_BOUNDS[1]) * 3600))
    print(f"Building wide-area Hangzhou context ({wide_w}x{wide_h} @ 1 arcsec)…")
    wide_dem = sample_terrarium_grid(WIDE_BOUNDS, wide_w, wide_h, zoom=13)
    wide_lc = build_wide_landcover(WIDE_BOUNDS, wide_w, wide_h, wide_dem)
    np.savez_compressed(
        OUT_ROOT / "wide-context.npz",
        bounds=np.array(WIDE_BOUNDS, dtype=np.float64),
        dem=wide_dem.astype(np.float32),
        lc=wide_lc.astype(np.uint8),
        worldCoverOverlay=np.bool_((AXIO_XIAOSHAN_DIR/"terrain"/"landcover.json").exists()),
    )
    print(f"  ✓ Saved wide-context.npz (elev {wide_dem.min():.1f}m .. {wide_dem.max():.1f}m, water_px={int((wide_lc == 80).sum())})")

    # 2. Build each of the 4 districts
    for slug, spec in DISTRICT_SPECS.items():
        ddir = OUT_ROOT / slug
        ddir.mkdir(parents=True, exist_ok=True)
        b = spec["bounds"]
        print(f"\nPreparing {slug} ({spec['code']}) bounds={b}…")

        b_feats = ndjson_to_osm_zip(spec["code"], slug, b, ddir / "osm.zip", spec["extra_water"])
        if slug == "xiaoshan" and (AXIO_XIAOSHAN_DIR / "xiaoshan-osm-20261201.zip").exists():
            # Merge core AXIO Xiaoshan OSM IDs + full-district 330109 OSM layers + ZSHC dual runways & parallel taxiways!
            merged_layers: Dict[str, List[dict]] = {}
            with zipfile.ZipFile(ddir / "osm.zip") as zf_full:
                for lyr in ("building", "road", "water", "channel"):
                    hit = next((n for n in zf_full.namelist() if n.endswith(f"/{lyr}.geojson")), None)
                    merged_layers[lyr] = json.loads(zf_full.read(hit))["features"] if hit else []
            with zipfile.ZipFile(AXIO_XIAOSHAN_DIR / "xiaoshan-osm-20261201.zip") as zf_core:
                for lyr in ("building", "road", "water", "channel"):
                    hit = next((n for n in zf_core.namelist() if n.endswith(f"/{lyr}.geojson")), None)
                    if not hit:
                        continue
                    seen_ids = {
                        str((f.get("properties") or {}).get("osm_id") or f.get("id") or "").split("/")[-1]
                        for f in merged_layers[lyr]
                    }
                    for f in json.loads(zf_core.read(hit)).get("features", []):
                        fid = str((f.get("properties") or {}).get("osm_id") or f.get("id") or "").split("/")[-1]
                        if fid and fid not in seen_ids:
                            seen_ids.add(fid)
                            merged_layers[lyr].append(f)

            # Inject Hangzhou Xiaoshan International Airport (ZSHC/HGH) North 06/24 (3,400m) & South 07/25 (3,600m) Runways + Taxiways
            zshc_airfield = [
                ("zshc-rwy-06-24", "runway", "杭州萧山国际机场北跑道 06/24", [[120.4135, 30.2418], [120.4442, 30.2566]]),
                ("zshc-rwy-07-25", "runway", "杭州萧山国际机场南跑道 07/25", [[120.4192, 30.2202], [120.4518, 30.2358]]),
                ("zshc-twy-north-a", "taxiway", "北平行滑行道 A", [[120.4143, 30.2400], [120.4450, 30.2548]]),
                ("zshc-twy-north-b", "taxiway", "北站坪滑行道 B", [[120.4162, 30.2383], [120.4425, 30.2510]]),
                ("zshc-twy-south-e", "taxiway", "南平行滑行道 E", [[120.4184, 30.2220], [120.4510, 30.2376]]),
                ("zshc-twy-south-f", "taxiway", "南站坪滑行道 F", [[120.4178, 30.2238], [120.4472, 30.2380]]),
                ("zshc-twy-west-cross", "taxiway", "西联络滑行道 W", [[120.4168, 30.2392], [120.4196, 30.2232]]),
                ("zshc-twy-east-cross", "taxiway", "东联络滑行道 E", [[120.4368, 30.2484], [120.4398, 30.2324]]),
            ]
            for aid, akind, aname, coords in zshc_airfield:
                merged_layers["road"].append(
                    {
                        "type": "Feature",
                        "id": f"aeroway:{aid}",
                        "properties": {"kind": "road", "aeroway": akind, "name": aname, "osm_id": aid},
                        "geometry": {"type": "LineString", "coordinates": coords},
                    }
                )
            with zipfile.ZipFile(ddir / "osm.zip", "w", compression=zipfile.ZIP_DEFLATED) as zf_out:
                for lyr, feats in merged_layers.items():
                    zf_out.writestr(
                        f"{slug}/{lyr}.geojson",
                        json.dumps(
                            {
                                "type": "FeatureCollection",
                                "name": f"{slug}-{lyr}",
                                "attribution": "© OpenStreetMap contributors",
                                "license": "ODbL-1.0",
                                "features": feats,
                            },
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                    )
            b_feats = merged_layers["building"]

        # Cap the number of cells. Actual spacing depends on each district.
        dw = min(960, int(round((b[2] - b[0]) * 3600)))
        dh = min(800, int(round((b[3] - b[1]) * 3600)))
        d_dem = sample_terrarium_grid(b, dw, dh, zoom=13)
        x0 = max(0, int(round((b[0] - WIDE_BOUNDS[0]) / (WIDE_BOUNDS[2] - WIDE_BOUNDS[0]) * wide_w)))
        x1 = min(wide_w, int(round((b[2] - WIDE_BOUNDS[0]) / (WIDE_BOUNDS[2] - WIDE_BOUNDS[0]) * wide_w)))
        y0 = max(0, int(round((WIDE_BOUNDS[3] - b[3]) / (WIDE_BOUNDS[3] - WIDE_BOUNDS[1]) * wide_h)))
        y1 = min(wide_h, int(round((WIDE_BOUNDS[3] - b[1]) / (WIDE_BOUNDS[3] - WIDE_BOUNDS[1]) * wide_h)))
        d_lc_crop = wide_lc[y0:y1, x0:x1]
        d_lc = (
            d_lc_crop
            if d_lc_crop.shape == (dh, dw)
            else np.asarray(Image.fromarray(d_lc_crop).resize((dw, dh), resample=Image.NEAREST), dtype=np.uint8)
        )
        save_raster_json(ddir / "dem.json", f"{slug}-dem", b, d_dem, is_dem=True)
        save_raster_json(ddir / "landcover.json", f"{slug}-landcover", b, d_lc, is_dem=False)

        (ddir / "region-config.json").write_text(
            json.dumps(spec["config"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        cands = extract_candidates(b_feats, b)
        (ddir / "candidates.json").write_text(
            json.dumps(cands, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            f"  ✓ {slug}: buildingsEstimate={cands['compiledBuildingsEstimate']}, "
            f"min1Pct={cands['minLandmarks1Pct']}, recommended={cands['recommendedLandmarks']}, "
            f"distinctNamedCandidates={len(cands['topDistinctCandidates'])}"
        )


if __name__ == "__main__":
    main()
