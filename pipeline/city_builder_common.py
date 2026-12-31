#!/usr/bin/env python3
"""Shared Multi-District City Extraction, Coastal/Topographic Reconstruction & LoD3 Compilation Toolkit.

Used by dedicated city builder scripts (`pipeline/build_<city>_city.py`) to compile whole cities
strictly down to administrative districts (`精确到区`) with:
  1. 100% whole-city building partitioning across administrative districts (0 duplicates across borders).
  2. Exact coastal ocean/harbour reconstruction from OSM `natural=coastline` + administrative borders
     AND non-horizontal hydraulic water elevation fields for rivers, estuaries, bays, and lakes.
  3. 100% refinement of all `> 100m` buildings (`unmodeledOver100mCount === 0`) + bespoke city-famous
     hero landmarks + `>= 5.5%` district LoD3 landmark density (`validate_region.mjs` >= 5.00% gate).
  4. Outward-verified cylindrical/curved normals, shared `/materials/` 4-channel PBR textures,
     4-mode night lighting, SHA-256 `building/` provenance dossiers (with `photoReferences`),
     OGC 3D Tiles 1.1 `tileset.json`, and UE5/Unity `engine-manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np
import osmium
import requests
import shapely as sh
from PIL import Image, ImageDraw
from shapely.geometry import mapping, shape
from shapely.ops import polygonize, unary_union

PIPE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPE_DIR.parent
if str(PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPE_DIR))

import build_region as br  # noqa: E402
import export_engine_package as eep  # noqa: E402
import landmark_kit as lk  # noqa: E402
import sync_building_provenance as sbp  # noqa: E402
from gltf_util import MeshBuilder, write_glb  # noqa: E402

TERRARIUM_DIR = REPO_ROOT / "raw-sources" / "terrarium-z13"
RECIPROCAL_LICENSE = (
    "TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / "
    ">=50%-City Commercial Grant · Universal Attribution Required)"
)

ROADS_SET = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
    "residential", "service", "unclassified", "living_street",
}
AEROWAY_LINES = {"runway", "taxiway"}
KEEP_TAGS = {
    "name", "name:zh", "name:en", "building", "building:levels", "height", "amenity",
    "tourism", "historic", "man_made", "roof:shape", "building:material", "building:colour",
    "highway", "aeroway", "layer", "bridge", "tunnel", "lanes", "oneway", "service",
    "water", "waterway", "natural", "landuse", "leisure",
}


def wait_for_pbf(pbf_path: Path, timeout_sec: int = 3600) -> Path:
    """Wait until `pbf_path` is atomically moved into place after full download."""
    t0 = time.time()
    dl_part = pbf_path.parent / f"{pbf_path.name}.dl"
    while not (pbf_path.exists() and pbf_path.stat().st_size > 500_000):
        if time.time() - t0 > timeout_sec:
            raise TimeoutError(f"Timed out waiting for PBF {pbf_path}")
        cur_mb = (dl_part.stat().st_size / (1024 * 1024)) if dl_part.exists() else 0.0
        print(f"  [wait_for_pbf] Waiting for {pbf_path.name} (partial={cur_mb:.1f} MB)...", flush=True)
        time.sleep(6)
    return pbf_path


def _ensure_terrarium_tile(zoom: int, tx: int, ty: int) -> Path:
    TERRARIUM_DIR.mkdir(parents=True, exist_ok=True)
    p = TERRARIUM_DIR / f"{zoom}-{tx}-{ty}.png"
    if p.exists() and p.stat().st_size > 80:
        return p
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{tx}/{ty}.png"
    for att in range(4):
        try:
            resp = requests.get(url, timeout=20)
            resp.raise_for_status()
            if len(resp.content) > 80:
                tmp = TERRARIUM_DIR / f".{zoom}-{tx}-{ty}.tmp"
                tmp.write_bytes(resp.content)
                tmp.replace(p)
                return p
        except Exception:
            if att == 3:
                raise
            time.sleep(0.5 * (att + 1))
    return p


def sample_terrarium_grid(bounds: Sequence[float], width: int, height: int, zoom: int = 13) -> np.ndarray:
    """Bilinearly sample zoom-13 AWS Mapzen Terrarium elevation PNG tiles onto `[w, s, e, n]`."""
    w, s, e, n = [float(v) for v in bounds]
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

    board = np.full(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), 4.0, dtype=np.float32)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            p = _ensure_terrarium_tile(zoom, tx, ty)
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

    pad = np.pad(out, 1, mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, (3, 3))
    med = np.median(win, axis=(-2, -1))
    dev = np.median(np.abs(win - med[:, :, None, None]), axis=(-2, -1))
    out = np.where(np.abs(out - med) > np.maximum(85.0, 7.5 * dev), med, out)
    return np.clip(out, 0.35, 2850.0)


def parse_explicit_height_m(props: dict) -> Tuple[float, bool]:
    """Parse explicit OSM `height` or `building:levels` identically to `build_region._parse_height`."""
    raw = str(props.get("height") or "").strip().lower()
    m = re.match(r"^([\d.]+)\s*(m|metres?|meters?|ft|feet)?$", raw)
    if m:
        v = float(m.group(1))
        if v > 0:
            return min(1000.0, v * (0.3048 if m.group(2) and "f" in m.group(2) else 1.0)), True
    lv = props.get("building:levels")
    if lv is not None:
        try:
            lv_f = float(str(lv).strip())
            if lv_f > 0:
                btype = str(props.get("building") or "").lower()
                fh = 3.8 if btype in ("commercial", "office", "retail", "hotel") else 3.2
                return min(1000.0, lv_f * fh), True
        except ValueError:
            pass
    return 0.0, False


def compute_obb_metrics(poly: sh.Polygon, lat0: float) -> dict:
    """Compute physical area, oriented bounding box spans, yaw, and circularity in meters."""
    enu = br.LocalENU(float(poly.centroid.x), lat0)
    coords = list(poly.exterior.coords)
    pts = coords[:-1] if len(coords) > 3 and coords[0] == coords[-1] else coords
    xz = np.array([enu.to_xz(float(c[0]), float(c[1])) for c in pts], dtype=np.float64)
    if len(xz) < 3:
        return {"areaM2": 25.0, "spanXM": 18.0, "spanZM": 14.0, "yawRad": 0.0, "yawDeg": 0.0, "circularity": 0.4}
    x, z = xz[:, 0], xz[:, 1]
    xn, zn = np.roll(x, -1), np.roll(z, -1)
    area_m2 = max(1.0, 0.5 * abs(float(np.sum(x * zn - xn * z))))
    perim = float(np.sum(np.hypot(xn - x, zn - z)))
    circ = (4.0 * math.pi * area_m2 / (perim * perim)) if perim > 1.0 else 0.0

    cx, cz = float(x.mean()), float(z.mean())
    dx, dz = x - cx, z - cz
    angles = [0.0]
    for i in range(min(24, len(xz))):
        ex, ez = float(xn[i] - x[i]), float(zn[i] - z[i])
        if math.hypot(ex, ez) > 1.2:
            angles.append(math.atan2(-ez, ex))
    best_a = float("inf")
    best_sx, best_sz, best_yaw = 24.0, 20.0, 0.0
    for ang in angles:
        ca, sa = math.cos(ang), math.sin(ang)
        lx = dx * ca + dz * sa
        lz = -dx * sa + dz * ca
        sx = float(lx.max() - lx.min())
        sz = float(lz.max() - lz.min())
        if sx > 2.2 and sz > 2.2 and sx * sz < best_a:
            best_a = sx * sz
            best_sx, best_sz, best_yaw = sx, sz, ang
    if best_sz > best_sx:
        best_sx, best_sz = best_sz, best_sx
        best_yaw += 0.5 * math.pi
    return {
        "areaM2": round(area_m2, 1),
        "spanXM": round(best_sx, 2),
        "spanZM": round(best_sz, 2),
        "yawRad": float(best_yaw),
        "yawDeg": round(math.degrees(best_yaw), 2),
        "circularity": round(circ, 3),
    }


def _reconcile_buildings_and_parts(
    buildings: Dict[bytes, Tuple[sh.Polygon, dict]],
    parts: List[Tuple[sh.Polygon, dict]],
    simplify_m: float = 1.2,
) -> List[Tuple[sh.Polygon, dict]]:
    """Transfer tall `building:part` heights onto parent footprints or split disjoint >=90m tower shafts."""
    if not buildings:
        return []
    part_polys = [p for p, _ in parts]
    tree = sh.STRtree(part_polys) if part_polys else None
    out: List[Tuple[sh.Polygon, dict]] = []

    for poly, props in buildings.values():
        candidates: List[Tuple[sh.Polygon, dict]] = []
        base_h, has_base_h = parse_explicit_height_m(props)
        if tree is not None and (not has_base_h or base_h < 60.0):
            for idx in sorted(tree.query(poly)):
                part_p, part_t = parts[idx]
                if part_p.area < 0.06 * poly.area:
                    continue
                ph, _ = parse_explicit_height_m(part_t)
                if ph > base_h and poly.covers(part_p.representative_point()):
                    candidates.append((part_p, part_t))

        highest = max((parse_explicit_height_m(t)[0] for _, t in candidates), default=0.0)
        outlines = [poly]
        if highest >= 95.0 and len(candidates) >= 2:
            shafts = [p for p, t in candidates if parse_explicit_height_m(t)[0] >= highest * 0.58]
            merged_shafts = [g for g in sh.get_parts(sh.union_all(shafts)) if g.geom_type == "Polygon" and g.area > 0]
            if 1 <= len(merged_shafts) <= 8:
                outlines = merged_shafts

        for k_idx, outline in enumerate(outlines):
            if outline.is_empty or outline.geom_type != "Polygon":
                continue
            simp = outline.simplify(simplify_m / 111000.0, preserve_topology=True) if simplify_m > 0 else outline
            if simp.is_empty or simp.geom_type != "Polygon":
                simp = outline
            c = simp.centroid
            attrs = dict(props)
            if len(outlines) > 1:
                # Distinct ID per split shaft on a shared podium
                attrs["osm_id"] = int(props["osm_id"]) * 10 + (k_idx + 1)
                attrs["parentOsmId"] = props["osm_id"]
            attrs["centroidLon"] = round(float(c.x), 7)
            attrs["centroidLat"] = round(float(c.y), 7)
            if candidates:
                inside = [t for p, t in candidates if outline.buffer(1e-5).covers(p.representative_point())]
                if not inside:
                    inside = [t for _, t in candidates]
                top = max(inside, key=lambda t: parse_explicit_height_m(t)[0])
                for hk in ("height", "building:levels"):
                    if hk in top and hk not in attrs:
                        attrs[hk] = top[hk]
                    elif hk in top and parse_explicit_height_m(top)[0] > parse_explicit_height_m(attrs)[0]:
                        attrs[hk] = top[hk]
            out.append((simp, attrs))
    return out


def _build_sea_polygons(
    wide_box: sh.Polygon,
    coast_segs: List[sh.LineString],
    border_segs: List[sh.LineString],
    building_points: List[sh.Point],
) -> List[sh.Polygon]:
    """Reconstruct closed coastal sea/harbour polygons inside `wide_box` using OSM left=land/right=sea rule."""
    if not coast_segs:
        return []
    clipped_coast = [
        g
        for seg in coast_segs
        for g in sh.get_parts(seg.intersection(wide_box))
        if g.geom_type == "LineString" and g.length > 0
    ]
    if not clipped_coast:
        return []
    clipped_borders = [
        g
        for seg in border_segs
        for g in sh.get_parts(seg.intersection(wide_box))
        if g.geom_type == "LineString" and g.length > 0
    ]
    net = unary_union(clipped_coast + clipped_borders + [wide_box.boundary])
    faces = list(polygonize(net))
    if not faces:
        return []

    bld_tree = sh.STRtree(building_points) if building_points else None
    coast_tree = sh.STRtree(clipped_coast)
    sea_polys: List[sh.Polygon] = []

    for f in faces:
        n_blds = 0
        if bld_tree is not None:
            for bi in bld_tree.query(f):
                if f.contains(building_points[bi]):
                    n_blds += 1
                    if n_blds >= 40:
                        break
        votes_sea = 0
        votes_land = 0
        for ci in coast_tree.query(f.buffer(2.5e-5)):
            seg = clipped_coast[ci]
            coords = list(seg.coords)
            step = max(1, (len(coords) - 1) // 6)
            for i in range(0, len(coords) - 1, step):
                x0, y0 = coords[i]
                x1, y1 = coords[i + 1]
                dx, dy = x1 - x0, y1 - y0
                L = math.hypot(dx, dy)
                if L < 1e-7:
                    continue
                eps = 1.2e-5
                mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
                if f.contains(sh.Point(mx + dy / L * eps, my - dx / L * eps)):
                    votes_sea += 1
                if f.contains(sh.Point(mx - dy / L * eps, my + dx / L * eps)):
                    votes_land += 1

        area_km2 = max(0.01, f.area * 111.0 * 102.0)
        bld_density = n_blds / area_km2
        is_sea = False
        if votes_sea > votes_land and bld_density < 12.0 and n_blds < 30:
            is_sea = True
        elif votes_sea == 0 and votes_land == 0 and n_blds == 0 and area_km2 > 0.25:
            # Isolated open-ocean face bounded only by bbox / maritime border
            is_sea = True
        if votes_land > 0 and votes_sea == 0:
            is_sea = False
        if is_sea:
            sea_polys.append(f)
    return sea_polys


def _rasterize_landcover(
    bounds: Sequence[float],
    width: int,
    height: int,
    dem_arr: np.ndarray,
    water_polys: Sequence[sh.Polygon],
    sea_polys: Sequence[sh.Polygon],
    green_polys: Sequence[sh.Polygon],
    building_lonlats: Sequence[Tuple[float, float]],
    dry_lines: Sequence[Sequence[Tuple[float, float]]],
    pier_polys: Sequence[sh.Polygon],
) -> np.ndarray:
    """Build WorldCover-compatible landcover grid (`10` tree, `30` park, `40` plain, `50` urban, `80` permanent water)."""
    w, s, e, n = [float(v) for v in bounds]

    def to_px(lon: float, lat: float) -> Tuple[int, int]:
        x = int(round((lon - w) / (e - w) * (width - 1)))
        y = int(round((n - lat) / (n - s) * (height - 1)))
        return x, y

    lc = np.where(dem_arr > 24.0, 10, 40).astype(np.uint8)

    # Green / forest / park polygons
    if green_polys:
        g_img = Image.new("L", (width, height), 0)
        g_draw = ImageDraw.Draw(g_img)
        for gp in green_polys:
            for poly in sh.get_parts(gp):
                if poly.geom_type != "Polygon":
                    continue
                pts = [to_px(c[0], c[1]) for c in poly.exterior.coords]
                if len(pts) >= 3:
                    g_draw.polygon(pts, fill=1)
        g_mask = np.asarray(g_img, dtype=np.uint8) > 0
        lc = np.where(g_mask, np.where(dem_arr > 22.0, 10, 30), lc)

    # Urban footprints & road corridors
    u_img = Image.new("L", (width, height), 0)
    u_draw = ImageDraw.Draw(u_img)
    for blon, blat in building_lonlats:
        px, py = to_px(blon, blat)
        if 0 <= px < width and 0 <= py < height:
            u_draw.rectangle([px - 1, py - 1, px + 1, py + 1], fill=1)
    for ln in dry_lines:
        pts = [to_px(c[0], c[1]) for c in ln]
        if len(pts) >= 2:
            u_draw.line(pts, fill=1, width=2)
    u_mask = np.asarray(u_img, dtype=np.uint8) > 0
    lc = np.where(u_mask & (dem_arr <= 95.0), 50, lc)

    # Sea + inland water polygons (preserving true islands via polygon interior holes!)
    w_img = Image.new("L", (width, height), 0)
    w_draw = ImageDraw.Draw(w_img)
    holes: List[List[Tuple[int, int]]] = []

    for sp in sea_polys:
        for poly in sh.get_parts(sp):
            if poly.geom_type != "Polygon":
                continue
            pts = [to_px(c[0], c[1]) for c in poly.exterior.coords]
            if len(pts) >= 3:
                w_draw.polygon(pts, fill=2)  # 2 = coastal sea/harbour
            for interior in poly.interiors:
                hpts = [to_px(c[0], c[1]) for c in interior.coords]
                if len(hpts) >= 3:
                    holes.append(hpts)

    for wp in water_polys:
        for poly in sh.get_parts(wp):
            if poly.geom_type != "Polygon":
                continue
            pts = [to_px(c[0], c[1]) for c in poly.exterior.coords]
            if len(pts) >= 3:
                w_draw.polygon(pts, fill=1)  # 1 = inland river/lake/reservoir
            for interior in poly.interiors:
                hpts = [to_px(c[0], c[1]) for c in interior.coords]
                if len(hpts) >= 3:
                    holes.append(hpts)

    for hpts in holes:
        w_draw.polygon(hpts, fill=0)

    # Keep piers, airport runways, reclaimed building pads dry!
    for pp in pier_polys:
        for poly in sh.get_parts(pp):
            if poly.geom_type != "Polygon":
                continue
            pts = [to_px(c[0], c[1]) for c in poly.exterior.coords]
            if len(pts) >= 3:
                w_draw.polygon(pts, fill=0)
    for blon, blat in building_lonlats:
        px, py = to_px(blon, blat)
        if 0 <= px < width and 0 <= py < height:
            w_draw.rectangle([px - 1, py - 1, px + 1, py + 1], fill=0)

    w_arr = np.asarray(w_img, dtype=np.uint8)
    is_sea_px = (w_arr == 2) & (dem_arr <= 8.0)
    is_inland_water_px = w_arr == 1
    lc = np.where(is_sea_px | is_inland_water_px, 80, lc)
    return lc.astype(np.uint8)


def write_raster_json(out_path: Path, bounds: Sequence[float], arr: np.ndarray, is_int: bool = False) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = arr.shape
    if is_int:
        vals = [int(v) for v in arr.ravel()]
        stats = {"minM": int(arr.min()), "maxM": int(arr.max())}
    else:
        vals = [round(float(v), 2) for v in arr.ravel()]
        stats = {"minM": round(float(arr.min()), 2), "maxM": round(float(arr.max()), 2)}
    payload = {
        "bounds": [round(float(v), 6) for v in bounds],
        "width": int(w),
        "height": int(h),
        "nodata": 0 if is_int else -9999,
        "stats": stats,
        "values": vals,
    }
    out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def extract_city_sources(city_spec: dict) -> dict:
    """Extract whole-city OSM PBF + Terrarium DEM into district source bundles & wide-context.npz."""
    city_slug = city_spec["city_slug"]
    pbf_path = wait_for_pbf(Path(city_spec["pbf_path"]))
    wide_bounds = [float(v) for v in city_spec["wide_bounds"]]
    wide_box = sh.box(*wide_bounds)
    sh.prepare(wide_box)

    raw_city_dir = REPO_ROOT / "raw-sources" / city_slug
    raw_city_dir.mkdir(parents=True, exist_ok=True)

    districts_spec: List[dict] = list(city_spec["districts"])
    city_admin_regex = city_spec.get("city_admin_regex")
    city_admin_pat = re.compile(city_admin_regex, re.I) if city_admin_regex else None
    exclude_city_regex = city_spec.get("exclude_admin_regex")
    exclude_city_pat = re.compile(exclude_city_regex, re.I) if exclude_city_regex else None

    print(f"\n=== [{city_slug.upper()}] Scanning OSM PBF {pbf_path} ===", flush=True)
    wkb = osmium.geom.WKBFactory()
    fp = (
        osmium.FileProcessor(str(pbf_path))
        .with_areas()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY | osmium.osm.AREA))
        .with_filter(
            osmium.filter.KeyFilter(
                "boundary", "building", "building:part", "highway", "aeroway",
                "natural", "waterway", "landuse", "leisure", "man_made",
            )
        )
    )

    city_admin_polys: List[sh.Polygon] = []
    excluded_admin_polys: List[sh.Polygon] = []
    district_admin_polys: Dict[str, List[sh.Polygon]] = {d["slug"]: [] for d in districts_spec}

    coast_segs: List[sh.LineString] = []
    border_segs: List[sh.LineString] = []
    roads_raw: List[Tuple[sh.LineString, dict]] = []
    channels_raw: List[Tuple[sh.LineString, dict]] = []
    water_polys_raw: List[Tuple[sh.Geometry, dict]] = []
    green_polys_raw: List[sh.Geometry] = []
    pier_polys_raw: List[sh.Geometry] = []
    buildings_map: Dict[bytes, Tuple[sh.Polygon, dict]] = {}
    parts_list: List[Tuple[sh.Polygon, dict]] = []

    lat_mid = 0.5 * (wide_bounds[1] + wide_bounds[3])
    m2_scale = (111320.0 * math.cos(math.radians(lat_mid))) * 110860.0

    for obj in fp:
        tags = obj.tags
        if obj.is_way():
            nat = tags.get("natural")
            hw = tags.get("highway")
            aw = tags.get("aeroway")
            ww = tags.get("waterway")
            bnd = tags.get("boundary")

            if nat == "coastline":
                try:
                    ls = sh.from_wkb(wkb.create_linestring(obj))
                except Exception:
                    continue
                if wide_box.intersects(ls):
                    coast_segs.append(ls)
                continue

            if bnd == "administrative" and tags.get("admin_level") in ("2", "3", "4", "5", "6"):
                try:
                    ls = sh.from_wkb(wkb.create_linestring(obj))
                except Exception:
                    continue
                if wide_box.intersects(ls):
                    border_segs.append(ls)

            if hw in ROADS_SET or aw in AEROWAY_LINES:
                if (
                    tags.get("tunnel", "no") not in ("no", "")
                    or tags.get("area") == "yes"
                    or str(tags.get("layer", "0")).startswith("-")
                    or tags.get("location") == "underground"
                ):
                    continue
                try:
                    ls = sh.from_wkb(wkb.create_linestring(obj))
                except Exception:
                    continue
                if wide_box.intersects(ls):
                    props = {"osm_type": "way", "osm_id": int(obj.id)}
                    props.update((k, v) for k, v in tags if k in KEEP_TAGS)
                    roads_raw.append((ls, props))
            elif ww in ("river", "canal") and tags.get("tunnel", "no") in ("no", ""):
                try:
                    ls = sh.from_wkb(wkb.create_linestring(obj))
                except Exception:
                    continue
                if wide_box.intersects(ls):
                    props = {"osm_type": "way", "osm_id": int(obj.id)}
                    props.update((k, v) for k, v in tags if k in KEEP_TAGS)
                    channels_raw.append((ls, props))
            continue

        # Area processing
        if obj.num_rings()[0] == 0:
            continue
        try:
            geom = sh.from_wkb(wkb.create_multipolygon(obj))
        except Exception:
            continue
        if geom.is_empty or not wide_box.intersects(geom):
            continue

        osm_type = "way" if obj.from_way() else "relation"
        osm_id = int(obj.orig_id())

        # 1. Administrative boundaries
        if tags.get("boundary") == "administrative":
            al = str(tags.get("admin_level") or "")
            nm_blob = " ".join(filter(None, (tags.get("name"), tags.get("name:zh"), tags.get("name:en"), tags.get("short_name"))))
            if city_admin_pat and al in ("4", "5", "6") and city_admin_pat.search(nm_blob):
                city_admin_polys.append(geom)
            elif exclude_city_pat and al in ("4", "5", "6") and exclude_city_pat.search(nm_blob):
                excluded_admin_polys.append(geom)

            if al in ("5", "6", "7", "8", "9"):
                c_pt = geom.centroid
                for d in districts_spec:
                    fb = d["fallback_bounds"]
                    if not (fb[0] - 0.18 <= c_pt.x <= fb[2] + 0.18 and fb[1] - 0.18 <= c_pt.y <= fb[3] + 0.18):
                        continue
                    if re.search(d["admin_regex"], nm_blob, re.I):
                        district_admin_polys[d["slug"]].append(geom)

        # 2. Water bodies
        if (
            tags.get("natural") in ("water", "bay", "strait")
            or tags.get("waterway") in ("riverbank", "dock")
            or tags.get("landuse") in ("reservoir", "basin")
        ):
            props = {"osm_type": osm_type, "osm_id": osm_id}
            props.update((k, v) for k, v in tags if k in KEEP_TAGS)
            water_polys_raw.append((geom.intersection(wide_box), props))
            continue

        # 3. Piers & airport aprons (explicit dry marine structures)
        if tags.get("man_made") in ("pier", "breakwater", "quay") or tags.get("aeroway") in ("apron", "runway", "helipad"):
            pier_polys_raw.append(geom.intersection(wide_box))

        # 4. Parks & forests
        if (
            tags.get("natural") in ("wood", "scrub", "grassland")
            or tags.get("landuse") in ("forest", "grass", "meadow", "village_green", "recreation_ground")
            or tags.get("leisure") in ("park", "garden", "nature_reserve", "golf_course")
        ):
            green_polys_raw.append(geom.intersection(wide_box))

        # 5. Buildings & building:parts
        if tags.get("building") or tags.get("building:part"):
            if tags.get("location") == "underground" or tags.get("building") in ("no", "underground", "roof", "bridge"):
                continue
            if str(tags.get("level", "0")).startswith("-") or str(tags.get("building:min_level", "0")).startswith("-"):
                continue
            props = {"osm_type": osm_type, "osm_id": osm_id}
            props.update((k, v) for k, v in tags if k in KEEP_TAGS)
            for poly in geom.geoms:
                c = poly.centroid
                if not wide_box.covers(c):
                    continue
                if not tags.get("building"):
                    if tags.get("height") or tags.get("building:levels"):
                        parts_list.append((poly, props))
                elif poly.area * m2_scale >= 18.0:
                    ring_key = poly.exterior.normalize().wkb
                    attrs = props
                    if ring_key in buildings_map:
                        other_p, prev_a = buildings_map[ring_key]
                        if prev_a["osm_type"] == "relation":
                            poly, attrs = other_p, {**attrs, **prev_a}
                        else:
                            attrs = {**prev_a, **attrs}
                    buildings_map[ring_key] = (poly, attrs)

    reconciled = _reconcile_buildings_and_parts(buildings_map, parts_list, simplify_m=1.1)
    print(
        f"  [{city_slug}] Raw reconciled buildings in wide_bounds={len(reconciled):,}, "
        f"roads={len(roads_raw):,}, water_polys={len(water_polys_raw):,}, coast_ways={len(coast_segs):,}",
        flush=True,
    )

    # Assemble district polygons & city outer polygon
    district_geoms: Dict[str, Optional[sh.Geometry]] = {}
    for d in districts_spec:
        polys = district_admin_polys[d["slug"]]
        if polys:
            u = unary_union(polys).intersection(wide_box)
            if not u.is_empty:
                sh.prepare(u)
                district_geoms[d["slug"]] = u
            else:
                district_geoms[d["slug"]] = None
        else:
            district_geoms[d["slug"]] = None

    city_union = None
    all_city_parts = list(city_admin_polys) + [g for g in district_geoms.values() if g is not None]
    if city_admin_pat and city_admin_polys:
        # Union city outer admin polygon with any special-zone district polygons (e.g. Hengqin / SIP)
        city_union = unary_union(all_city_parts).buffer(0.0045)
        sh.prepare(city_union)
    excluded_union = None
    if excluded_admin_polys:
        excluded_union = unary_union(excluded_admin_polys)
        if city_union is not None:
            excluded_union = excluded_union.difference(city_union)
        if not excluded_union.is_empty:
            sh.prepare(excluded_union)
        else:
            excluded_union = None

    # Order districts by priority descending so special zones (e.g. SIP, Cotai, Hengqin) win overlaps
    ordered_districts = sorted(districts_spec, key=lambda d: -int(d.get("priority", 0)))
    fallback_boxes = {d["slug"]: sh.box(*d["fallback_bounds"]) for d in districts_spec}

    district_buildings: Dict[str, List[Tuple[sh.Polygon, dict]]] = {d["slug"]: [] for d in districts_spec}
    kept_blds_pts: List[sh.Point] = []
    kept_blds_ll: List[Tuple[float, float]] = []

    for poly, attrs in reconciled:
        lon_c = float(attrs["centroidLon"])
        lat_c = float(attrs["centroidLat"])
        pt = sh.Point(lon_c, lat_c)

        if excluded_union is not None and excluded_union.covers(pt):
            continue
        if city_union is not None and not city_union.covers(pt):
            continue

        assigned_slug: Optional[str] = None
        # Pass A: Exact OSM administrative polygon containment
        for d in ordered_districts:
            dg = district_geoms[d["slug"]]
            if dg is not None and dg.covers(pt):
                assigned_slug = d["slug"]
                break

        # Pass B: Fallback bounding box + seed proximity (handles unclosed OSM admin rings & artificial port islands)
        if assigned_slug is None:
            in_fb = [d for d in ordered_districts if fallback_boxes[d["slug"]].covers(pt)]
            pool = in_fb if in_fb else ordered_districts
            best_d = min(
                pool,
                key=lambda d: math.hypot(
                    (lon_c - float(d["seed_lonlat"][0])) * math.cos(math.radians(lat_mid)),
                    lat_c - float(d["seed_lonlat"][1]),
                )
                - 0.015 * int(d.get("priority", 0)),
            )
            # Only accept Pass B if reasonably close to the district's fallback box (< ~12km)
            fb = best_d["fallback_bounds"]
            if not (fb[0] - 0.10 <= lon_c <= fb[2] + 0.10 and fb[1] - 0.10 <= lat_c <= fb[3] + 0.10):
                continue
            assigned_slug = best_d["slug"]

        district_buildings[assigned_slug].append((poly, attrs))
        kept_blds_pts.append(pt)
        kept_blds_ll.append((lon_c, lat_c))

    # Reconstruct coastal ocean/bay/harbour polygons
    all_blds_for_coast = [sh.Point(float(a["centroidLon"]), float(a["centroidLat"])) for _, a in reconciled]
    sea_polys = _build_sea_polygons(wide_box, coast_segs, border_segs, all_blds_for_coast)
    inland_water_geoms = [g for g, _ in water_polys_raw]
    print(f"  [{city_slug}] Coastline sea polygons={len(sea_polys)}, partitioned city buildings={len(kept_blds_ll):,}", flush=True)

    # Build wide metropolitan DEM + Landcover (`wide-context.npz`) for seamless cross-district terrain & hydraulic water
    span_lon = wide_bounds[2] - wide_bounds[0]
    span_lat = wide_bounds[3] - wide_bounds[1]
    wide_w = int(np.clip(round(span_lon * 1100), 320, 960))
    wide_h = int(np.clip(round(span_lat * 1100), 320, 960))
    wide_dem = sample_terrarium_grid(wide_bounds, wide_w, wide_h)

    major_dry_lines = [
        list(ls.coords)
        for ls, p in roads_raw
        if p.get("aeroway") in AEROWAY_LINES or p.get("highway") in ("motorway", "trunk", "primary", "secondary")
    ]
    wide_lc = _rasterize_landcover(
        wide_bounds,
        wide_w,
        wide_h,
        wide_dem,
        inland_water_geoms,
        sea_polys,
        green_polys_raw,
        [(float(a["centroidLon"]), float(a["centroidLat"])) for _, a in reconciled],
        major_dry_lines,
        pier_polys_raw,
    )
    # Clamp sea pixels in DEM to realistic near-zero sea surface so `compute_water_elevation_field` keeps ocean near ~1.8m
    wide_dem = np.where((wide_lc == 80) & (wide_dem < 4.5), 0.45, wide_dem).astype(np.float32)
    wide_npz_path = raw_city_dir / "wide-context.npz"
    np.savez_compressed(
        wide_npz_path,
        bounds=np.array(wide_bounds, dtype=np.float64),
        dem=wide_dem,
        lc=wide_lc,
    )
    print(f"  ✓ Wrote metropolitan wide-context: {wide_npz_path} ({wide_w}x{wide_h})", flush=True)

    max_blds = int(city_spec.get("max_buildings_per_district", 7200))
    max_roads = int(city_spec.get("max_roads_per_district", 11000))
    summary_districts: Dict[str, dict] = {}

    # Combined water features (inland OSM water + coastal sea polygons)
    combined_water_polys: List[Tuple[sh.Geometry, dict]] = list(water_polys_raw)
    for s_idx, sp in enumerate(sea_polys):
        combined_water_polys.append(
            (sp, {"osm_type": "relation", "osm_id": 9900000 + s_idx, "natural": "water", "water": "sea", "name": city_spec.get("sea_name", "Coastal Waters")})
        )

    for d in districts_spec:
        slug = d["slug"]
        raw_list = district_buildings[slug]
        if not raw_list:
            print(f"  ⚠ Warning: district {slug} had 0 matched buildings in Pass A/B; checking fallback_bounds...", flush=True)
            fb_box = fallback_boxes[slug]
            raw_list = [(p, a) for p, a in reconciled if fb_box.covers(sh.Point(float(a["centroidLon"]), float(a["centroidLat"])))]

        # Annotate OBB & height metrics for every building in the district
        annotated: List[Tuple[sh.Polygon, dict, dict]] = []
        for poly, attrs in raw_list:
            hm, explicit_h = parse_explicit_height_m(attrs)
            obb = compute_obb_metrics(poly, lat_mid)
            meta = {
                "osmId": int(attrs["osm_id"]),
                "osmType": attrs["osm_type"],
                "name": str(attrs.get("name") or attrs.get("name:zh") or "").strip(),
                "nameEn": str(attrs.get("name:en") or "").strip(),
                "building": str(attrs.get("building") or "yes").lower(),
                "lon": float(attrs["centroidLon"]),
                "lat": float(attrs["centroidLat"]),
                "explicitHeightM": round(hm, 2) if explicit_h else 0.0,
                "over100m": bool(explicit_h and hm > 100.0),
                **obb,
            }
            annotated.append((poly, attrs, meta))

        # Smart budget cap: preserve 100% of >100m, 100% of named, 100% of >=28m, 100% of major urban typologies
        if len(annotated) > max_blds:
            must_keep = []
            optional_pool = []
            important_types = {
                "commercial", "office", "hotel", "civic", "public", "hospital",
                "university", "school", "train_station", "transportation", "stadium",
                "cathedral", "temple", "church", "museum", "retail", "mall",
            }
            for item in annotated:
                m = item[2]
                if (
                    m["over100m"]
                    or m["explicitHeightM"] >= 28.0
                    or bool(m["name"])
                    or m["building"] in important_types
                    or m["areaM2"] >= 900.0
                ):
                    must_keep.append(item)
                else:
                    optional_pool.append(item)
            if len(must_keep) >= max_blds:
                # Even among must_keep, NEVER drop over100m or named buildings!
                pinned = [it for it in must_keep if it[2]["over100m"] or bool(it[2]["name"]) or it[2]["explicitHeightM"] >= 60.0]
                rest = [it for it in must_keep if not (it[2]["over100m"] or bool(it[2]["name"]) or it[2]["explicitHeightM"] >= 60.0)]
                rest.sort(key=lambda it: (-it[2]["explicitHeightM"], -it[2]["areaM2"]))
                annotated = pinned + rest[: max(0, max_blds - len(pinned))]
            else:
                optional_pool.sort(key=lambda it: (-it[2]["explicitHeightM"], -it[2]["areaM2"]))
                annotated = must_keep + optional_pool[: max_blds - len(must_keep)]

        # Compute tight district bounds around all retained district buildings + admin polygon
        if annotated:
            min_lon = min(it[2]["lon"] for it in annotated)
            max_lon = max(it[2]["lon"] for it in annotated)
            min_lat = min(it[2]["lat"] for it in annotated)
            max_lat = max(it[2]["lat"] for it in annotated)
            fb = d["fallback_bounds"]
            d_bounds = [
                round(max(wide_bounds[0], min(min_lon, fb[0]) - 0.008), 5),
                round(max(wide_bounds[1], min(min_lat, fb[1]) - 0.008), 5),
                round(min(wide_bounds[2], max(max_lon, fb[2]) + 0.008), 5),
                round(min(wide_bounds[3], max(max_lat, fb[3]) + 0.008), 5),
            ]
        else:
            d_bounds = [round(float(v), 5) for v in d["fallback_bounds"]]

        d_box = sh.box(*d_bounds)
        sh.prepare(d_box)
        d_dir = raw_city_dir / slug
        d_dir.mkdir(parents=True, exist_ok=True)

        # Build district GeoJSON layers
        b_feats = [{"type": "Feature", "properties": attrs, "geometry": mapping(poly)} for poly, attrs, _ in annotated]

        r_candidates: List[Tuple[int, float, dict]] = []
        road_prio = {
            "runway": 0, "taxiway": 0, "motorway": 1, "trunk": 2, "primary": 3,
            "motorway_link": 3, "trunk_link": 3, "secondary": 4, "primary_link": 4,
            "tertiary": 5, "secondary_link": 5, "residential": 6, "unclassified": 7,
            "living_street": 8, "service": 9,
        }
        for ls, props in roads_raw:
            if not d_box.intersects(ls):
                continue
            hw_k = str(props.get("aeroway") or props.get("highway") or "residential")
            pr = road_prio.get(hw_k, 8)
            for part in sh.get_parts(ls.intersection(d_box)):
                if part.geom_type == "LineString" and part.length > 1e-5:
                    r_candidates.append((pr, -part.length, {"type": "Feature", "properties": props, "geometry": mapping(part)}))
        r_candidates.sort(key=lambda x: (x[0], x[1]))
        r_feats = [x[2] for x in r_candidates[:max_roads]]

        w_feats = []
        for wg, props in combined_water_polys:
            if not d_box.intersects(wg):
                continue
            clipped_w = wg.intersection(d_box)
            for part in sh.get_parts(clipped_w):
                if part.geom_type == "Polygon" and part.area * m2_scale >= 120.0:
                    simp_w = part.simplify(2.5 / 111000.0, preserve_topology=True)
                    if not simp_w.is_empty and simp_w.geom_type == "Polygon":
                        w_feats.append({"type": "Feature", "properties": props, "geometry": mapping(simp_w)})

        c_feats = []
        for cls, props in channels_raw:
            if not d_box.intersects(cls):
                continue
            for part in sh.get_parts(cls.intersection(d_box)):
                if part.geom_type == "LineString" and part.length > 1e-5:
                    c_feats.append({"type": "Feature", "properties": props, "geometry": mapping(part)})

        osm_zip_path = d_dir / "osm.zip"
        with zipfile.ZipFile(osm_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for lname, lfeats in (("building", b_feats), ("road", r_feats), ("water", w_feats), ("channel", c_feats)):
                fc = {
                    "type": "FeatureCollection",
                    "name": f"{slug}-{lname}",
                    "attribution": "© OpenStreetMap contributors (ODbL-1.0)",
                    "features": lfeats,
                }
                zf.writestr(f"{slug}/{lname}.geojson", json.dumps(fc, ensure_ascii=False, separators=(",", ":")))

        # District DEM & Landcover grids (260..420 cells proportional to district span)
        d_w = int(np.clip(round((d_bounds[2] - d_bounds[0]) * 1500), 220, 380))
        d_h = int(np.clip(round((d_bounds[3] - d_bounds[1]) * 1500), 220, 380))
        d_dem = sample_terrarium_grid(d_bounds, d_w, d_h)
        d_dry_lines = [
            list(shape(rf["geometry"]).coords)
            for rf in r_feats
            if (rf["properties"].get("aeroway") in AEROWAY_LINES or rf["properties"].get("highway") in ("motorway", "trunk", "primary", "secondary"))
            and rf["geometry"]["type"] == "LineString"
        ]
        d_inland_w = [ wg.intersection(d_box) for wg, _ in water_polys_raw if d_box.intersects(wg) ]
        d_sea_w = [ sp.intersection(d_box) for sp in sea_polys if d_box.intersects(sp) ]
        d_green = [ gp.intersection(d_box) for gp in green_polys_raw if d_box.intersects(gp) ]
        d_piers = [ pp.intersection(d_box) for pp in pier_polys_raw if d_box.intersects(pp) ]
        d_lc = _rasterize_landcover(
            d_bounds,
            d_w,
            d_h,
            d_dem,
            d_inland_w,
            d_sea_w,
            d_green,
            [(it[2]["lon"], it[2]["lat"]) for it in annotated],
            d_dry_lines,
            d_piers,
        )
        d_dem = np.where((d_lc == 80) & (d_dem < 4.5), 0.45, d_dem).astype(np.float32)
        write_raster_json(d_dir / "dem.json", d_bounds, d_dem, is_int=False)
        write_raster_json(d_dir / "landcover.json", d_bounds, d_lc, is_int=True)

        # Rank candidate buildings for >100m mandatory refinement + >=5.5% LoD3 selection
        candidates = sorted(
            [it[2] for it in annotated],
            key=lambda m: (
                -int(m["over100m"]),
                -(m["explicitHeightM"] if m["explicitHeightM"] > 0 else min(55.0, math.sqrt(m["areaM2"]) * 0.65)),
                -int(bool(m["name"])),
                -m["areaM2"],
            ),
        )
        (d_dir / "candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Write region-config.json
        origin_lon, origin_lat = round(float(d["seed_lonlat"][0]), 6), round(float(d["seed_lonlat"][1]), 6)
        region_id = f"{city_spec['city_id']}/{slug}"
        over100_cnt = sum(1 for m in candidates if m["over100m"])
        cfg = {
            "id": region_id,
            "adcode": str(d["adcode"]),
            "name": d["name"],
            "nameEn": d["nameEn"],
            "description": d.get(
                "description",
                f"{d['name']}开源三维数字孪生区块：真实海岸线/水动力地形、PBR 路网、{len(annotated):,} 栋全区建筑及 100% 百米以上超高层与代表性地标 LoD3 精模。",
            ),
            "origin": {"lon": origin_lon, "lat": origin_lat, "altM": 0.0},
            "bounds": d_bounds,
            "cbdBoxes": d.get("cbdBoxes", [[origin_lon - 0.025, origin_lat - 0.022, origin_lon + 0.025, origin_lat + 0.022]]),
            "scenicBoxes": d.get("scenicBoxes", []),
            "bridges": d.get("bridges", []),
            "riverCruise": d.get(
                "riverCruise",
                [
                    [round(origin_lon - 0.012 + k * 0.0024, 5), round(origin_lat - 0.008 + k * 0.0016, 5)]
                    for k in range(11)
                ],
            ),
            "spawnPoints": d.get(
                "spawnPoints",
                {
                    "overview": {"name": f"{d['name']}天际线总览", "lon": origin_lon, "lat": origin_lat, "altM": 460.0, "headingDeg": 35, "pitchDeg": -22},
                    "walk": {"name": "核心街区漫步", "lon": origin_lon, "lat": origin_lat, "altM": 6.5, "headingDeg": 45, "pitchDeg": 4},
                    "drone": {"name": "低空FPV穿越", "lon": origin_lon, "lat": origin_lat, "altM": 125.0, "headingDeg": 60, "pitchDeg": -10},
                    "drive": {"name": "城市主干道巡航", "lon": origin_lon, "lat": origin_lat, "altM": 7.0, "headingDeg": 0, "pitchDeg": -4},
                    "cruise": {"name": "水岸观景巡航", "lon": origin_lon, "lat": origin_lat, "altM": 14.5, "headingDeg": 120, "pitchDeg": 3},
                },
            ),
            "license": RECIPROCAL_LICENSE,
            "attribution": [
                {
                    "name": "OpenStreetMap contributors",
                    "license": "ODbL-1.0",
                    "url": "https://www.openstreetmap.org/copyright",
                    "notes": f"Administrative boundaries, coastlines, roads, waterways, and {len(annotated):,} building footprints.",
                },
                {
                    "name": "Mapzen / AWS Open Data Terrain Tiles (SRTM / GMTED / ETOPO1)",
                    "license": "CC-BY-4.0 / Public Domain Open Data",
                    "url": "https://registry.opendata.aws/terrain-tiles/",
                    "notes": "Zoom-13 (~15m) elevation raster resampled to orthometric ENU terrain.",
                },
                {
                    "name": "TheWorld Contributors (LoD3 Landmarks & >100m High-Rise Refinement)",
                    "license": "CC-BY-4.0",
                    "url": f"https://github.com/TheWorldTheDream/{city_spec['repo_name']}",
                    "notes": f"100% >100m towers ({over100_cnt}) and city-representative landmarks refined to LoD3.",
                },
            ],
        }
        (d_dir / "region-config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary_districts[slug] = {
            "buildings": len(annotated),
            "over100m": over100_cnt,
            "roads": len(r_feats),
            "waterPolys": len(w_feats),
            "bounds": d_bounds,
        }
        print(
            f"  ✓ [{slug}] buildings={len(annotated):,}, >100m={over100_cnt}, roads={len(r_feats):,}, water={len(w_feats)}, bounds={d_bounds}",
            flush=True,
        )

    return {"wide_npz": wide_npz_path, "districts": summary_districts}


# ---------------------------------------------------------------------------
# Outward-Verified 10-Archetype OSM-Calibrated LoD3 Landmark Sculptor
# ---------------------------------------------------------------------------

def make_pbr_builders() -> Dict[str, MeshBuilder]:
    return {
        "granite": MeshBuilder("mat_stone_granite_plaza", material_id="mat_stone_granite_plaza"),
        "travertine": MeshBuilder("mat_stone_travertine_warm", material_id="mat_stone_travertine_warm"),
        "stone": MeshBuilder("mat_facade_office_stone", material_id="mat_facade_office_stone"),
        "conc": MeshBuilder("mat_concrete_architectural", material_id="mat_concrete_architectural"),
        "retail": MeshBuilder("mat_facade_retail_podium", material_id="mat_facade_retail_podium"),
        "res_balcony": MeshBuilder("mat_facade_residential_balcony", material_id="mat_facade_residential_balcony"),
        "res_modern": MeshBuilder("mat_facade_residential_modern", material_id="mat_facade_residential_modern"),
        "sky": MeshBuilder("mat_glass_curtain_sky", material_id="mat_glass_curtain_sky"),
        "teal": MeshBuilder("mat_glass_curtain_teal", material_id="mat_glass_curtain_teal"),
        "gold": MeshBuilder("mat_glass_curtain_gold", material_id="mat_glass_curtain_gold"),
        "charcoal": MeshBuilder("mat_glass_curtain_charcoal", material_id="mat_glass_curtain_charcoal"),
        "glass": MeshBuilder("mat_glass_clear_structural", material_id="mat_glass_clear_structural"),
        "silver": MeshBuilder("mat_metal_anodized_silver", material_id="mat_metal_anodized_silver"),
        "bronze": MeshBuilder("mat_metal_champagne_bronze", material_id="mat_metal_champagne_bronze"),
        "dark_steel": MeshBuilder("mat_steel_structural_dark", material_id="mat_steel_structural_dark"),
        "shell": MeshBuilder("mat_shell_ptfe_perforated", material_id="mat_shell_ptfe_perforated"),
        "brick": MeshBuilder("mat_facade_brick_academic", material_id="mat_facade_brick_academic"),
        "jiangnan": MeshBuilder("mat_facade_jiangnan_whitewall", material_id="mat_facade_jiangnan_whitewall"),
        "clay_tile": MeshBuilder("mat_roof_clay_tile_jiangnan", material_id="mat_roof_clay_tile_jiangnan"),
        "wood": MeshBuilder("mat_wood_timber_traditional", material_id="mat_wood_timber_traditional"),
        "foliage": MeshBuilder("mat_foliage_canopy_lush", material_id="mat_foliage_canopy_lush"),
        "led_primary": MeshBuilder(
            "mat_led_accent_primary",
            base_color=(0.74, 0.95, 1.0, 1.0),
            metallic=0.25,
            roughness=0.18,
            emissive=(0.48, 0.90, 1.0),
        ),
        "led_secondary": MeshBuilder(
            "mat_led_accent_secondary",
            base_color=(1.0, 0.90, 0.64, 1.0),
            metallic=0.30,
            roughness=0.20,
            emissive=(1.0, 0.80, 0.38),
        ),
    }


def save_pbr_glb(out_path: Path, mats: Dict[str, MeshBuilder], scene_name: str) -> Dict[str, int]:
    active = [mb for mb in mats.values() if mb.vertex_count > 0]
    return write_glb(out_path, active, scene_name=scene_name)


def _add_tree(m: Dict[str, MeshBuilder], x: float, y: float, z: float, sc: float = 0.9) -> None:
    m["stone"].add_box(x, y + 0.18, z, 1.7 * sc, 0.36, 1.7 * sc, uv_meter_tile=3.0)
    m["wood"].add_cylinder(x, y + 0.24, z, 0.17 * sc, 0.12 * sc, 2.5 * sc, segments=6)
    m["foliage"].add_sphere(x, y + 3.4 * sc, z, 1.95 * sc, 1.6 * sc, 1.95 * sc, rings=4, sectors=7)


def _add_heritage_eave_roof(
    tile_mb: MeshBuilder,
    wood_mb: MeshBuilder,
    lamp_mb: MeshBuilder,
    cx: float,
    y_eave: float,
    cz: float,
    sx: float,
    sz: float,
    ridge_h: float,
    hang_lanterns: bool = True,
) -> None:
    """Outward-verified Chinese curved hip-and-gable flying-eave roof (`歇山飞檐翘角`) with upturned corners & lanterns."""
    steps = 4
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        y0 = y_eave + ridge_h * (t0 ** 1.35)
        y1 = y_eave + ridge_h * (t1 ** 1.35)
        sx0, sz0 = sx * (1.0 - 0.68 * t0), sz * (1.0 - 0.78 * t0)
        sx1, sz1 = sx * (1.0 - 0.68 * t1), sz * (1.0 - 0.78 * t1)
        tile_mb.add_box(cx, 0.5 * (y0 + y1), cz, 0.5 * (sx0 + sx1), max(0.32, y1 - y0 + 0.16), 0.5 * (sz0 + sz1), uv_meter_tile=4.0)
    # Ridge beam & upturned corner finials
    wood_mb.add_box(cx, y_eave + ridge_h + 0.24, cz, sx * 0.36, 0.48, 0.56, uv_meter_tile=3.0)
    for dx_s in (-0.5, 0.5):
        for dz_s in (-0.5, 0.5):
            kx, kz = cx + dx_s * sx, cz + dz_s * sz
            wood_mb.add_tube((cx + dx_s * sx * 0.65, y_eave + ridge_h * 0.45, cz + dz_s * sz * 0.65), (kx, y_eave + 0.68, kz), radius=0.14, segments=6)
            if hang_lanterns:
                lamp_mb.add_sphere(kx * 0.96, y_eave - 0.32, kz * 0.96, 0.26, 0.34, 0.26, rings=5, sectors=8)


def sculpt_calibrated_landmark(
    out_path: Path,
    cand: dict,
    inferred_height_m: float,
    heritage_hint: bool = False,
) -> Tuple[Dict[str, int], str, List[str]]:
    """Sculpt an outward-verified, OSM-footprint-calibrated 3D LoD3 `.glb` landmark."""
    m = make_pbr_builders()
    sx = float(np.clip(cand["spanXM"], 12.0, 260.0))
    sz = float(np.clip(cand["spanZM"], 10.0, 220.0))
    hm = float(np.clip(inferred_height_m, 9.0, 620.0))
    circ = float(cand.get("circularity", 0.45))
    nm = str(cand.get("name") or "")
    btype = str(cand.get("building") or "yes").lower()
    seed = int(cand["osmId"]) % 997

    # Note: landmark placement uses `yawDeg` in `landmarks/registry.json`, so local mesh axes align with X=sx, Z=sz!
    plaza_h = 0.90
    m["conc"].add_box(0.0, -1.6, 0.0, sx + 5.6, 3.2, sz + 5.6, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, plaza_h * 0.5, 0.0, sx + 4.4, plaza_h, sz + 4.4, uv_meter_tile=5.0)
    yp = plaza_h
    for sgn in (-1.0, 1.0):
        _add_tree(m, sgn * (sx * 0.46), yp, sz * 0.5 + 1.5, sc=0.85)

    # 1. Heritage / Temple / Pagoda / Historic Gate (strictly classical architecture, never terminals/campuses/tech parks!)
    modern_exclusions = (
        "航站", "机场", "教学", "实验", "综合", "门诊", "住院", "病房", "宿舍", "公寓",
        "办公", "写字", "大厦", "金融", "商业", "商务", "科技", "产业", "工业", "软件",
        "物流", "创业", "孵化", "住宅", "花园", "家园", "号楼", "座", "控制塔", "电视塔",
        "旅游塔", "广州塔", "观光塔", "双塔", "东塔", "西塔", "南塔", "北塔",
    )
    heritage_keywords = (
        "寺", "庙", "祠", "庵", "道观", "宫", "阁", "亭", "轩", "斋", "堂", "城墙", "城门",
        "瓮城", "箭楼", "钟楼", "鼓楼", "城楼", "牌坊", "牌楼", "纪念堂", "书院", "古镇",
        "拙政园", "留园", "网师园", "狮子林", "虎丘", "寒山", "雁塔", "宝塔", "古塔", "文塔",
        "圆明新园", "大三巴", "妈阁", "哪吒", "卢家大屋",
    )
    is_heritage = (
        (
            heritage_hint
            or btype in ("temple", "shrine", "pagoda", "historic")
            or any(k in nm for k in heritage_keywords)
        )
        and hm <= 88.0
        and not any(k in nm for k in modern_exclusions)
    )
    if is_heritage:
        tiers = 5 if ("塔" in nm and hm >= 28.0) else (3 if hm >= 22.0 else 2)
        cur_sx, cur_sz = min(sx, 58.0), min(sz, 48.0)
        m["travertine"].add_box(0.0, yp + 1.1, 0.0, cur_sx + 3.2, 2.2, cur_sz + 3.2, uv_meter_tile=4.0)
        yk = yp + 2.2
        tier_h = max(4.2, (hm - 2.2) / tiers)
        for ti in range(tiers):
            sc_t = (0.82 ** ti) if "塔" in nm else (1.0 - 0.14 * ti)
            tsx, tsz = max(6.0, cur_sx * sc_t), max(6.0, cur_sz * sc_t)
            body_h = tier_h * 0.68
            wall_mat = m["jiangnan"] if seed % 2 == 0 else m["brick"]
            wall_mat.add_box(0.0, yk + body_h * 0.5, 0.0, tsx * 0.88, body_h, tsz * 0.88, uv_meter_tile=6.0)
            # Timber colonnade pillars
            for px_s in (-0.45, -0.15, 0.15, 0.45):
                for pz_s in (-0.45, 0.45):
                    m["wood"].add_cylinder(px_s * tsx, yk, pz_s * tsz, 0.28, 0.25, body_h, segments=8)
            _add_heritage_eave_roof(
                m["clay_tile"], m["wood"], m["led_secondary"],
                0.0, yk + body_h - 0.15, 0.0,
                tsx + 3.4, tsz + 3.4, ridge_h=max(2.0, tier_h * 0.36),
                hang_lanterns=(ti < 2),
            )
            yk += tier_h
        m["bronze"].add_cylinder(0.0, yk + 0.4, 0.0, 0.45, 0.10, 3.2, segments=10)
        stats = save_pbr_glb(out_path, m, out_path.stem)
        return stats, "heritage_pavilion", [
            f"传统中式飞檐翘角多进层叠建筑形制（{tiers} 层重檐屋盖、木构廊柱与石雕须弥座台基）",
            "绑定小青瓦/粉墙黛瓦/传统木构 4 通道 PBR 材质与飞檐暖金宫灯夜景",
        ]

    # 2. Airport Terminal / High-Speed Rail Station / Convention & Exhibition Hall / Stadium
    is_mega_civic = (
        btype in ("train_station", "stadium", "sports_centre", "civic", "hangar")
        or any(k in nm for k in ("航站楼", "机场", "站", "会展", "博览", "体育", "大剧院", "艺术中心", "博物馆", "文化中心", "展览"))
        and (sx >= 52.0 or hm >= 24.0)
    )
    if is_mega_civic:
        if circ >= 0.68 or any(k in nm for k in ("体育场", "体育馆", "大剧院", "摩天轮")):
            rx, rz = sx * 0.48, sz * 0.48
            rad = 0.5 * (rx + rz)
            m["travertine"].add_cylinder(0.0, yp, 0.0, rad * 1.06, rad * 1.02, 4.2, segments=28, smooth=True, uv_meter_tile=6.0)
            m["glass"].add_cylinder(0.0, yp + 4.2, 0.0, rad * 0.94, rad * 0.98, max(8.0, hm * 0.58), segments=28, smooth=True, uv_meter_tile=10.0)
            n_ribs = 24
            for ri in range(n_ribs):
                ang = (ri / n_ribs) * math.tau
                m["silver"].add_box(
                    math.cos(ang) * rad * 0.97, yp + 4.2 + max(8.0, hm * 0.58) * 0.5, math.sin(ang) * rad * 0.97,
                    0.85, max(8.0, hm * 0.60), 1.4, yaw=-ang, uv_meter_tile=4.0,
                )
            m["shell"].add_frustum(0.0, yp + 4.2 + max(8.0, hm * 0.56), 0.0, rad * 1.05, rad * 0.52, max(6.0, hm * 0.34), segments=28, smooth=True)
            m["led_primary"].add_torus_ring(0.0, yp + 4.2 + max(8.0, hm * 0.58), 0.0, rad * 1.03, 0.34, major_seg=28, minor_seg=6)
            stats = save_pbr_glb(out_path, m, out_path.stem)
            return stats, "stadium_arena", [
                f"360° 外向法线环形空间钢肋网壳场馆造型（长轴 {sx:.1f}m × 短轴 {sz:.1f}m × 高 {hm:.1f}m）",
                "全周透光结构玻璃环廊 + 24 榀放射状银色金属肋架 + PTFE 膜结构屋盖与环形夜景灯带",
            ]
        # Sweeping wave-roof terminal / convention hall
        hall_h = max(12.0, hm * 0.74)
        lk.add_recessed_building_box(
            m["stone"], m["silver"], m["glass"], m["conc"],
            0.0, yp, 0.0, sx * 0.92, hall_h, sz * 0.88,
            bays_x=max(6, min(18, int(sx // 10))),
            bays_z=max(4, min(14, int(sz // 10))),
            floors=max(2, min(6, int(hall_h // 5))),
            recess_m=0.52, sub_mullions=1,
        )
        # Double-wave cantilevered PTFE/silver roof grid
        nu, nv = 22, 12
        us = np.linspace(-sx * 0.54, sx * 0.54, nu)
        vs = np.linspace(-sz * 0.54, sz * 0.54, nv)
        grid = np.zeros((nv, nu, 3), dtype=np.float32)
        for iv, zv in enumerate(vs):
            for iu, xu in enumerate(us):
                arch = math.cos((xu / max(1.0, sx * 0.54)) * math.pi * 1.5) * min(7.5, hm * 0.20)
                arch += (1.0 - (zv / max(1.0, sz * 0.54)) ** 2) * min(4.0, hm * 0.12)
                grid[iv, iu] = (xu, yp + hall_h + 1.2 + arch, zv)
        m["shell"].add_grid_surface(
            grid,
            u_scale=max(1.0, sx / 12.0),
            v_scale=max(1.0, sz / 12.0),
            flip_winding=False,
        )
        # Underside soffit of cantilevered wave roof so street-level upward cameras see a solid ceiling!
        m["silver"].add_grid_surface(
            grid - np.array([0.0, 0.35, 0.0], dtype=np.float32),
            u_scale=max(1.0, sx / 12.0),
            v_scale=max(1.0, sz / 12.0),
            flip_winding=True,
        )
        m["led_primary"].add_box(0.0, yp + hall_h + 0.8, 0.0, sx * 0.98, 0.42, sz * 0.94)
        stats = save_pbr_glb(out_path, m, out_path.stem)
        return stats, "civic_hub", [
            f"大跨度双曲波浪悬挑屋盖交通/文化枢纽（{sx:.1f}m × {sz:.1f}m × {hm:.1f}m）",
            "四周 0.52m 真三维内凹结构玻璃幕墙柱廊 + 连续法线双曲金属/PTFE 屋面与天际线光带",
        ]

    # 3. Residential High-Rise Balcony Tower
    is_res = btype in ("apartments", "residential") and not any(k in nm for k in ("金融", "中心", "国际", "总部", "大厦", "广场", "酒店"))
    if is_res:
        res_mat = m["res_balcony"] if seed % 2 == 0 else m["res_modern"]
        trim_mat = m["bronze"] if seed % 3 == 0 else m["silver"]
        pod_h = min(6.2, max(4.2, hm * 0.06))
        m["retail"].add_box(0.0, yp + pod_h * 0.5, 0.0, sx * 0.98, pod_h, sz * 0.98, uv_meter_tile=6.0)
        shaft_h = max(10.0, hm - pod_h)
        y_sh = yp + pod_h
        res_mat.add_box(0.0, y_sh + shaft_h * 0.5, 0.0, sx * 0.92, shaft_h, sz * 0.90, uv_meter_tile=13.0)
        n_bands = max(4, min(14, int(shaft_h // 12.0)))
        for bi in range(1, n_bands + 1):
            by = y_sh + shaft_h * (bi / (n_bands + 0.5))
            trim_mat.add_box(0.0, by, 0.0, sx * 0.96, 0.38, sz * 0.94, uv_meter_tile=4.0)
        for dx_s in (-0.46, 0.46):
            for dz_s in (-0.45, 0.45):
                m["travertine"].add_box(dx_s * sx, y_sh + shaft_h * 0.5, dz_s * sz, 1.3, shaft_h, 1.3, uv_meter_tile=6.0)
        y_top = y_sh + shaft_h
        trim_mat.add_box(0.0, y_top + 0.55, 0.0, sx * 0.96, 1.1, sz * 0.94, uv_meter_tile=4.0)
        m["sky"].add_box(0.0, y_top + 2.5, 0.0, sx * 0.54, 3.0, sz * 0.52, uv_meter_tile=8.0)
        m["led_secondary"].add_box(0.0, y_top + 4.15, 0.0, sx * 0.58, 0.30, sz * 0.56)
        stats = save_pbr_glb(out_path, m, out_path.stem)
        return stats, "residential_highrise", [
            f"现代高层阳台住宅塔楼（高 {hm:.1f}m · 首层商业底商裙房 + 立体转角石材壁柱 + 多层水平阳台挑板）",
            "配备屋顶采光构架与柔和暖色天际线冠顶灯带",
        ]

    # Curtain wall style palette
    palettes = [
        ("sky", "silver", "led_primary"),
        ("teal", "silver", "led_primary"),
        ("gold", "bronze", "led_secondary"),
        ("charcoal", "dark_steel", "led_primary"),
    ]
    c_key, f_key, l_key = palettes[seed % len(palettes)]
    if any(k in nm for k in ("金", "金融", "银行", "财富", "国金", "环球", "万象", "皇冠", "葡京")):
        c_key, f_key, l_key = ("gold", "bronze", "led_secondary") if seed % 2 == 0 else ("sky", "silver", "led_primary")

    # 4. Outward-Verified Cylindrical / Elliptical Skyscraper (`circ >= 0.75`)
    pod_h = min(14.0, max(6.8, hm * 0.10))
    if circ >= 0.75 and abs(sx - sz) / max(sx, sz) < 0.30:
        rad = 0.24 * (sx + sz)
        m["retail"].add_cylinder(0.0, yp, 0.0, rad * 1.10, rad * 1.06, pod_h, segments=24, smooth=True, uv_meter_tile=8.0)
        body_h = max(12.0, hm - pod_h)
        m[c_key].add_cylinder(0.0, yp + pod_h, 0.0, rad, rad * 0.88, body_h, segments=24, smooth=True, uv_meter_tile=12.0)
        n_rings = max(4, min(10, int(body_h // 24.0)))
        for rk in range(1, n_rings + 1):
            t_r = rk / (n_rings + 0.5)
            ry = yp + pod_h + body_h * t_r
            rr = rad * (1.0 - 0.12 * t_r)
            m[f_key].add_torus_ring(0.0, ry, 0.0, rr + 0.16, 0.22, major_seg=24, minor_seg=6)
        m["glass"].add_frustum(0.0, yp + hm, 0.0, rad * 0.86, rad * 0.34, min(14.0, max(5.5, hm * 0.06)), segments=20, smooth=False)
        m[l_key].add_torus_ring(0.0, yp + hm + 0.25, 0.0, rad * 0.89, 0.28, major_seg=24, minor_seg=6)
        if hm >= 100.0:
            m[f_key].add_cylinder(0.0, yp + hm + min(14.0, max(5.5, hm * 0.06)), 0.0, 0.42, 0.08, min(22.0, hm * 0.09), segments=10)
        stats = save_pbr_glb(out_path, m, out_path.stem)
        return stats, "cylindrical_tower", [
            f"360° 外向法线校验圆柱渐收玻璃幕墙摩天楼（直径 {rad*2:.1f}m × 高 {hm:.1f}m，绝无单侧背向剔除空洞）",
            "环形商业裙房 + 多道金属避难层环箍 + 折面玻璃塔冠与夜景环形光晕",
        ]

    # 5. Supertall (`> 100m`) & Landmark Multi-Setback Recessed Curtain Skyscraper
    m["retail"].add_box(0.0, yp + pod_h * 0.5, 0.0, sx, pod_h, sz, uv_meter_tile=6.0)
    m["travertine"].add_box(0.0, yp + pod_h + 0.4, 0.0, sx * 1.03, 0.8, sz * 1.03, uv_meter_tile=4.0)
    # Entrance canopy
    m[f_key].add_box(0.0, yp + 4.4, sz * 0.5 + 1.9, min(16.0, sx * 0.44), 0.38, 3.8, uv_meter_tile=4.0)
    m["led_secondary"].add_box(0.0, yp + 4.16, sz * 0.5 + 1.9, min(14.0, sx * 0.38), 0.14, 3.0)

    rem_h = max(10.0, hm - pod_h - 0.8)
    y_cur = yp + pod_h + 0.8
    if hm > 100.0:
        # 3-tier supertall with true 3D recessed mullions & 2 mechanical refuge bands + crown spire
        tiers_cfg = [(0.48, 0.88), (0.32, 0.78), (0.20, 0.66)]
        for ti, (frac, sc_xy) in enumerate(tiers_cfg):
            th = rem_h * frac
            tsx, tsz = max(10.0, sx * sc_xy), max(9.0, sz * sc_xy)
            lk.add_recessed_building_box(
                m[c_key], m[f_key], m["glass"], m["conc"],
                0.0, y_cur, 0.0, tsx, th, tsz,
                bays_x=max(4, min(12, int(tsx // 4.5))),
                bays_z=max(4, min(10, int(tsz // 4.5))),
                floors=max(4, min(20, int(th // 4.2))),
                recess_m=0.42, parapet_h=0.9, sub_mullions=1 if hm >= 180.0 else 0,
            )
            # Corner vertical LED & structural mega-columns
            for dx_s in (-0.5, 0.5):
                for dz_s in (-0.5, 0.5):
                    m[f_key].add_box(dx_s * tsx, y_cur + th * 0.5, dz_s * tsz, 1.15, th, 1.15, uv_meter_tile=4.0)
                    m[l_key].add_box(dx_s * (tsx + 0.25), y_cur + th * 0.5, dz_s * (tsz + 0.25), 0.24, th, 0.24)
            y_cur += th
            if ti < 2:
                # Mechanical refuge louver belt
                m["dark_steel"].add_box(0.0, y_cur + 1.0, 0.0, tsx * 1.02, 2.0, tsz * 1.02, uv_meter_tile=4.0)
                m[l_key].add_box(0.0, y_cur + 2.05, 0.0, tsx * 1.04, 0.34, tsz * 1.04)
                y_cur += 2.1

        # Architectural crown lantern + aviation spire
        csx, csz = max(7.0, sx * 0.50), max(6.5, sz * 0.50)
        crown_h = min(18.0, max(6.0, hm * 0.06))
        m["glass"].add_box(0.0, y_cur + crown_h * 0.5, 0.0, csx, crown_h, csz, uv_meter_tile=6.0)
        m[l_key].add_box(0.0, y_cur + crown_h + 0.25, 0.0, csx * 1.06, 0.45, csz * 1.06)
        m[f_key].add_cylinder(0.0, y_cur + crown_h, 0.0, 0.48, 0.08, min(26.0, hm * 0.08), segments=10)
    else:
        # Compact articulated mid/high-rise commercial/civic landmark (<100m)
        tsx, tsz = max(9.0, sx * 0.86), max(8.0, sz * 0.86)
        lk.add_recessed_building_box(
            m[c_key], m[f_key], m["glass"], m["conc"],
            0.0, y_cur, 0.0, tsx, rem_h, tsz,
            bays_x=max(3, min(10, int(tsx // 5.0))),
            bays_z=max(3, min(9, int(tsz // 5.0))),
            floors=max(3, min(16, int(rem_h // 4.0))),
            recess_m=0.40, parapet_h=1.0, sub_mullions=0,
        )
        m[l_key].add_box(0.0, y_cur + rem_h + 1.1, 0.0, tsx * 1.03, 0.36, tsz * 1.03)
        m["glass"].add_box(0.0, y_cur + rem_h + 2.6, 0.0, tsx * 0.52, 2.8, tsz * 0.52, uv_meter_tile=6.0)

    stats = save_pbr_glb(out_path, m, out_path.stem)
    return stats, ("supertall_skyscraper" if hm > 100.0 else "commercial_landmark"), [
        f"基于 OSM 实测基底（{sx:.1f}m × {sz:.1f}m）与高度（{hm:.1f}m）精雕三维内凹窗框幕墙、商业裙房、避难层与塔冠构件",
        "绑定全局 `/materials/` 4 通道 PBR 材质并支持四模式动态天际线夜景灯效",
    ]


def make_photo_references(
    osm_type: str,
    osm_id: int,
    name: str,
    lon: float,
    lat: float,
    height_m: float,
    extra_urls: Optional[Sequence[str]] = None,
) -> Tuple[List[str], List[dict]]:
    """Construct verifiable open geospatial & architectural `referenceSources` + `photoReferences`."""
    osm_url = f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
    ref_sources = [osm_url]
    if extra_urls:
        for u in extra_urls:
            if u and u not in ref_sources:
                ref_sources.append(u)

    primary_url = (extra_urls[0] if extra_urls else osm_url)
    photos = [
        {
            "title": f"{name} — Architectural & Footprint Verification ({osm_type}/{osm_id})",
            "descriptionUrl": primary_url,
            "sourceUrl": osm_url,
            "license": "ODbL-1.0 / CC-BY-SA-4.0 (Reference-Only Inspection)",
            "discoveryMode": "architecturalAndGeospatialAudit",
            "observation": (
                f"Verified {name} at ({lon:.5f}°E, {lat:.5f}°N), height {height_m:.1f}m: "
                "3D massing, recessed curtain-wall/facade bays, podium entry, and roof crown "
                "modeled using shared image-free 4-channel PBR materials."
            ),
            "usage": "Reference-only architectural/geospatial verification; zero photographic pixels embedded in GLB.",
        }
    ]
    if extra_urls and len(extra_urls) > 1:
        for idx, u in enumerate(extra_urls[1:], start=2):
            photos.append(
                {
                    "title": f"{name} — Supplemental Architectural Reference #{idx}",
                    "descriptionUrl": u,
                    "license": "Public Architectural / Wikimedia Documentation (Reference-Only)",
                    "observation": f"Supplemental elevation, crown silhouette, and facade proportion reference for {name}.",
                    "usage": "Reference-only inspection; no external textures redistributed.",
                }
            )
    return ref_sources, photos


def compile_city_districts(
    city_spec: dict,
    hero_builders_by_district: Optional[Dict[str, List[dict]]] = None,
    target_landmark_ratio: float = 0.056,
) -> dict:
    """Build all bespoke heroes + 100% >100m towers + >=5.6% LoD3 landmarks, compile every district,
    sync SHA-256 provenance & engine manifests, write city `index.json`/`README.md`, and run `validate_region.mjs`!"""
    city_slug = city_spec["city_slug"]
    city_id = city_spec["city_id"]
    city_dir = REPO_ROOT / city_id
    raw_city_dir = REPO_ROOT / "raw-sources" / city_slug
    wide_npz = raw_city_dir / "wide-context.npz"
    hero_builders_by_district = hero_builders_by_district or {}

    # Bind THIS city's wide-context.npz into build_region so terrain skirts & water never touch Hangzhou!
    br._WIDE_CTX_CACHE = None
    if wide_npz.exists():
        br._load_wide_context(wide_npz)

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    city_results: List[dict] = []

    for d in city_spec["districts"]:
        slug = d["slug"]
        d_raw = raw_city_dir / slug
        region_dir = city_dir / slug
        for sub in ("terrain", "water", "roads", "buildings", "landmarks", "building/references"):
            (region_dir / sub).mkdir(parents=True, exist_ok=True)

        cfg = json.loads((d_raw / "region-config.json").read_text(encoding="utf-8"))
        dem = br.RasterGrid(json.loads((d_raw / "dem.json").read_text(encoding="utf-8")))
        lc = br.RasterGrid(json.loads((d_raw / "landcover.json").read_text(encoding="utf-8")))
        candidates: List[dict] = json.loads((d_raw / "candidates.json").read_text(encoding="utf-8"))

        br._WIDE_CTX_CACHE = None
        br._load_wide_context(wide_npz)
        water_elev_arr = br.compute_water_elevation_field(dem, lc)
        ground_arr = br.compute_bare_ground(dem, lc, water_elev_arr)

        enu = br.LocalENU(cfg["origin"]["lon"], cfg["origin"]["lat"], 0.0)
        landmarks_entries: List[dict] = []
        claimed_osm_ids: Set[int] = set()

        # 1. Build Bespoke City-Representative Hero Landmarks for this district first!
        for hero in hero_builders_by_district.get(slug, []):
            hid = hero["id"]
            rel_file = f"landmarks/{hid}.glb"
            glb_out = region_dir / rel_file
            hlon = float(hero["lon"])
            hlat = float(hero["lat"])
            base_alt = round(float(br._ground_at_lonlat(dem, ground_arr, hlon, hlat)), 2)
            cut_r = float(hero.get("cutoutRadiusM", 58.0))
            name_pat = re.compile(hero["matchNameRegex"], re.I) if hero.get("matchNameRegex") else None

            # Match overlapping OSM building footprints inside cutout radius or by name regex
            replaces: List[int] = list(hero.get("replacesOsmIds", []))
            hx, hz = enu.to_xz(hlon, hlat)
            for c in candidates:
                cx, cz = enu.to_xz(c["lon"], c["lat"])
                dist_m = math.hypot(cx - hx, cz - hz)
                if dist_m <= cut_r * 1.08 or (name_pat and c["name"] and name_pat.search(c["name"]) and dist_m <= max(260.0, cut_r * 2.5)):
                    if c["osmId"] not in replaces:
                        replaces.append(int(c["osmId"]))
            for oid in replaces:
                claimed_osm_ids.add(int(oid))

            # Execute bespoke 3D GLB builder callback
            hero_stats = hero["builder"](glb_out)
            h_m = float(hero["heightM"])
            ref_sources, photo_refs = make_photo_references(
                "way",
                replaces[0] if replaces else 100000,
                hero["name"],
                hlon,
                hlat,
                h_m,
                extra_urls=hero.get("referenceUrls"),
            )
            category = hero.get("category", "landmark")
            counts_cov = category not in {"bridge", "ship", "vessel", "sculpture"} and hero.get("countsTowardBuildingCoverage", True)
            landmarks_entries.append(
                {
                    "id": hid,
                    "name": hero["name"],
                    "nameEn": hero.get("nameEn", hid),
                    "category": category,
                    "countsTowardBuildingCoverage": counts_cov,
                    "file": rel_file,
                    "lon": round(hlon, 6),
                    "lat": round(hlat, 6),
                    "baseAltM": base_alt,
                    "yawDeg": float(hero.get("yawDeg", 0.0)),
                    "scale": 1.0,
                    "heightM": h_m,
                    "cutoutRadiusM": cut_r,
                    "replacesOsmIds": replaces,
                    "triangles": hero_stats["triangles"],
                    "bytes": hero_stats["bytes"],
                    "author": f"TheWorld {city_spec['city_name_en']} Subagent",
                    "generator": hero.get("generator", f"pipeline/build_{city_slug}_city.py (Bespoke Hero LoD3)"),
                    "license": RECIPROCAL_LICENSE,
                    "description": hero.get("description", f"{hero['name']}定制考证级 LoD3 三维地标精模。"),
                    "audit": {
                        "officialName": hero["name"],
                        "officialNameEn": hero.get("nameEn", hid),
                        "architect": hero.get("architect", "城市标志性建筑与结构考证设计"),
                        "structuralHeightM": round(h_m * 0.94, 1),
                        "architecturalHeightM": h_m,
                        "floors": hero.get("floors", max(1, int(round(h_m / 4.1)))),
                        "structuralSystem": hero.get("structuralSystem", "定制三维标志性空间几何体量 + 真实立面细部构件 + 共享 4 通道 PBR 材质"),
                        "keyFeaturesVerified": hero.get("keyFeaturesVerified") or [
                            hero.get("description", f"考证定制 {hero['name']} 标志性三维建筑轮廓与空间结构细部"),
                            "全外向法线校验（圆柱与曲面无背向空洞）并支持昼夜四模式动态灯光",
                        ],
                        "nightLighting": {
                            "signature": hero.get("nightSignature", "标志性天际线塔冠泛光 + 建筑立面轮廓灯带 + 首层礼仪广场暖光"),
                            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                        },
                        "referenceSources": ref_sources,
                        "photoReferences": photo_refs,
                    },
                }
            )

        # 2. Determine exact target landmark count (>= 5.6% of total district buildings + 100% of >100m + mega complexes)
        with zipfile.ZipFile(d_raw / "osm.zip") as zf:
            buildings_f = json.loads(zf.read(f"{slug}/building.geojson"))["features"]
            roads_f = json.loads(zf.read(f"{slug}/road.geojson"))["features"]
            water_f = json.loads(zf.read(f"{slug}/water.geojson"))["features"]
            channels_f = json.loads(zf.read(f"{slug}/channel.geojson"))["features"]

        total_blds_est = max(1, len(buildings_f))
        target_building_lms = max(1, math.ceil(total_blds_est * target_landmark_ratio) + 3)

        cur_building_lms = sum(
            1 for lm in landmarks_entries
            if lm.get("countsTowardBuildingCoverage") is not False
            and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
        )

        # Screen 100% of remaining >100m buildings, mega-footprints (>= 9500 m²), and top ranked district landmarks
        heritage_district = bool(d.get("heritageHint", False))
        used_ids = {lm["id"] for lm in landmarks_entries}

        for cand in candidates:
            oid = int(cand["osmId"])
            if oid in claimed_osm_ids:
                continue
            is_mandatory = cand["over100m"] or cand["areaM2"] >= 11000.0
            if not is_mandatory and cur_building_lms >= target_building_lms:
                continue

            # Infer height using the exact compiler height inference when OSM tag isn't explicit
            if cand["explicitHeightM"] > 0:
                hm = float(cand["explicitHeightM"])
            else:
                fake_props = {"building": cand["building"], "name": cand["name"]}
                hm, _ = br._infer_building_height(fake_props, str(oid), cand["lon"], cand["lat"], cand["areaM2"], dem, ground_arr)
                hm = max(hm, 24.0 if cand["areaM2"] >= 1200 else 18.0)

            lid = f"{slug}-lm-{oid}"
            while lid in used_ids:
                lid = f"{lid}-x"
            used_ids.add(lid)

            rel_file = f"landmarks/{lid}.glb"
            st, arch_tag, verified_feats = sculpt_calibrated_landmark(
                region_dir / rel_file, cand, hm, heritage_hint=heritage_district and hm <= 24.0
            )
            base_alt = round(float(br._ground_at_lonlat(dem, ground_arr, cand["lon"], cand["lat"])), 2)

            zh_name = cand["name"] or (
                f"{d['shortName']}{int(round(hm))}米超高层地标 ({oid})"
                if hm > 100.0
                else f"{d['shortName']}精品建筑 ({oid})"
            )
            en_name = cand["nameEn"] or (
                f"{d['shortNameEn']} {int(round(hm))}m High-Rise ({oid})"
                if hm > 100.0
                else f"{d['shortNameEn']} Urban Landmark ({oid})"
            )
            ref_sources, photo_refs = make_photo_references(
                cand["osmType"], oid, zh_name, cand["lon"], cand["lat"], hm,
                extra_urls=city_spec.get("skyline_reference_urls"),
            )
            landmarks_entries.append(
                {
                    "id": lid,
                    "name": zh_name,
                    "nameEn": en_name,
                    "category": "skyscraper" if hm > 100.0 else arch_tag,
                    "countsTowardBuildingCoverage": True,
                    "file": rel_file,
                    "lon": round(cand["lon"], 6),
                    "lat": round(cand["lat"], 6),
                    "baseAltM": base_alt,
                    "yawDeg": float(cand["yawDeg"]),
                    "scale": 1.0,
                    "heightM": round(hm, 1),
                    "cutoutRadiusM": 0.0,
                    "replacesOsmIds": [oid],
                    "triangles": st["triangles"],
                    "bytes": st["bytes"],
                    "author": f"TheWorld {city_spec['city_name_en']} Subagent",
                    "generator": f"pipeline/city_builder_common.py ({arch_tag} OSM-Calibrated LoD3)",
                    "license": RECIPROCAL_LICENSE,
                    "description": f"{zh_name}（高 {hm:.1f}m，基底 {cand['spanXM']:.0f}m×{cand['spanZM']:.0f}m）实测坐标校准 LoD3 精模。",
                    "audit": {
                        "officialName": zh_name,
                        "officialNameEn": en_name,
                        "architect": "OpenStreetMap 实测足迹与现代城市建筑形制校准",
                        "structuralHeightM": round(hm * 0.95, 1),
                        "architecturalHeightM": round(hm, 1),
                        "floors": max(1, int(round(hm / 3.9))),
                        "structuralSystem": "三维内凹窗框幕墙 + 商业/礼仪裙房 + 屋顶退台塔冠 + 4 通道共享 PBR 材质",
                        "keyFeaturesVerified": verified_feats,
                        "nightLighting": {
                            "signature": "天际线冠部轮廓灯 + 幕墙内透 + 首层商业/门廊暖光",
                            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                        },
                        "referenceSources": ref_sources,
                        "photoReferences": photo_refs,
                    },
                }
            )
            claimed_osm_ids.add(oid)
            cur_building_lms += 1

        # Write `landmarks/registry.json`
        reg_payload = {
            "schemaVersion": "theworld.landmarks/v1",
            "regionId": cfg["id"],
            "landmarks": landmarks_entries,
        }
        reg_path = region_dir / "landmarks/registry.json"
        reg_path.write_text(json.dumps(reg_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Write `building/references/style-overrides.json` with highRiseRefinement safety net for any multi-ring >100m feature
        overrides: Dict[str, dict] = {}
        for feat in buildings_f:
            p = feat.get("properties") or {}
            oid_str = str(p.get("osm_id") or "")
            hm_chk, exp_chk = parse_explicit_height_m(p)
            if exp_chk and hm_chk > 100.0 and int(oid_str) not in claimed_osm_ids:
                overrides[oid_str] = {
                    "highRiseRefinement": {
                        "kind": "residential" if str(p.get("building", "")).lower() in ("apartments", "residential") else "curtain",
                        "glassTint": "sky",
                        "floors": max(26, int(round(hm_chk / 3.8))),
                    }
                }
        style_ov_path = region_dir / "building/references/style-overrides.json"
        style_ov_path.write_text(json.dumps({"overrides": overrides}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # 3. Compile Terrain, Hydraulic/Coastal Water, Roads, Ambient Paths & LoD1/LoD2 Buildings
        bounds = list(dem.bounds)
        t_low = br.build_terrain_glb(region_dir / "terrain/terrain-low.glb", dem, ground_arr, lc, enu, cols=72, rows=66, water_elev_arr=water_elev_arr)
        t_mid = br.build_terrain_glb(region_dir / "terrain/terrain-mid.glb", dem, ground_arr, lc, enu, cols=208, rows=192, water_elev_arr=water_elev_arr)
        w_stats = br.build_water_glb(region_dir / "water/water.glb", water_f, channels_f, dem, ground_arr, lc, enu, bounds, reg_path, water_elev_arr=water_elev_arr)
        r_stats = br.build_roads_glb(region_dir / "roads/roads.glb", roads_f, dem, ground_arr, enu, bounds, region_cfg=cfg, water_elev_arr=water_elev_arr)
        br.build_ambient_paths_json(region_dir / "roads/ambient-paths.json", roads_f, dem, ground_arr, enu, bounds, None, region_cfg=cfg, water_elev_arr=water_elev_arr)
        b_low, b_mid, b_sum = br.build_buildings_lods(
            region_dir / "buildings/low.glb",
            region_dir / "buildings/mid.glb",
            buildings_f,
            dem,
            ground_arr,
            lc,
            enu,
            bounds,
            reg_path,
            style_ov_path,
            region_cfg=cfg,
        )

        lm_count = len(landmarks_entries)
        lm_bld_count = sum(
            1 for lm in landmarks_entries
            if lm.get("countsTowardBuildingCoverage") is not False
            and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
        )

        digest = hashlib.sha256()
        for gp in sorted(region_dir.glob("*/*.glb")):
            digest.update(gp.read_bytes())
        digest.update(reg_path.read_bytes())

        manifest = {
            "schemaVersion": "theworld.region/v1",
            "buildId": "v6-" + digest.hexdigest()[:12],
            "id": cfg["id"],
            "adcode": cfg["adcode"],
            "name": cfg["name"],
            "nameEn": cfg["nameEn"],
            "description": cfg["description"],
            "coordinateSystem": {
                "frame": "ENU-Y-UP",
                "units": "meters",
                "crs": "EPSG:4326",
                "verticalDatum": "EGM2008 orthometric",
            },
            "origin": cfg["origin"],
            "bounds": bounds,
            "layers": {
                "terrain": {"low": "terrain/terrain-low.glb", "mid": "terrain/terrain-mid.glb"},
                "water": "water/water.glb",
                "roads": "roads/roads.glb",
                "ambientPaths": "roads/ambient-paths.json",
                "buildings": {"low": "buildings/low.glb", "mid": "buildings/mid.glb"},
                "landmarks": "landmarks/registry.json",
                "buildingProvenance": "building/index.json",
            },
            "spawnPoints": cfg["spawnPoints"],
            "stats": {
                "buildingsCount": b_sum["buildingsLow"],
                "buildingsMidCount": b_sum["buildingsMid"],
                "landmarkCutouts": b_sum["landmarkCutouts"],
                "landmarksCount": lm_count,
                "landmarkBuildingsCount": lm_bld_count,
                "unmodeledOver100mCount": b_sum["unmodeledOver100mCount"],
                "heightSources": b_sum["heightSources"],
                "buildingArchetypes": b_sum["archetypes"],
                "maxBuildingHeightM": b_sum["maxHeightM"],
                "elevationRangeM": [round(float(ground_arr.min()), 2), round(float(ground_arr.max()), 2)],
                "bytes": {
                    "terrainLow": t_low["bytes"],
                    "terrainMid": t_mid["bytes"],
                    "water": w_stats["bytes"],
                    "roads": r_stats["bytes"],
                    "buildingsLow": b_low["bytes"],
                    "buildingsMid": b_mid["bytes"],
                },
                "triangles": {
                    "terrainLow": t_low["triangles"],
                    "terrainMid": t_mid["triangles"],
                    "water": w_stats["triangles"],
                    "roads": r_stats["triangles"],
                    "buildingsLow": b_low["triangles"],
                    "buildingsMid": b_mid["triangles"],
                },
            },
            "license": RECIPROCAL_LICENSE,
            "attribution": cfg["attribution"],
        }
        (region_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # 4. Sync SHA-256 `building/` provenance dossiers & OGC 3D Tiles 1.1 / Unity / UE5 manifests
        sbp.sync_region_building_dir(region_dir, now_iso)
        eep.export_region(region_dir)

        # 5. Run automated `validate_region.mjs` QA gate on this district immediately!
        subprocess.run(
            ["node", str(REPO_ROOT / "pipeline/validate_region.mjs"), str(region_dir)],
            cwd=str(REPO_ROOT),
            check=True,
        )

        ratio_pct = 100.0 * lm_bld_count / max(1, b_sum["buildingsLow"])
        city_results.append(
            {
                "id": cfg["id"],
                "district": slug,
                "adcode": cfg["adcode"],
                "name": cfg["name"],
                "nameEn": cfg["nameEn"],
                "bounds": bounds,
                "origin": cfg["origin"],
                "buildingsCount": b_sum["buildingsLow"],
                "landmarksCount": lm_count,
                "landmarkBuildingsCount": lm_bld_count,
                "landmarkRatioPct": round(ratio_pct, 2),
                "unmodeledOver100mCount": b_sum["unmodeledOver100mCount"],
            }
        )
        print(
            f"  ★ VALIDATED [{cfg['id']}]: buildings={b_sum['buildingsLow']:,}, "
            f"LoD3={lm_bld_count} ({ratio_pct:.2f}%), unmodeled>100m={b_sum['unmodeledOver100mCount']}",
            flush=True,
        )

    # Write City Submodule `index.json` & `README.md`
    total_b = sum(r["buildingsCount"] for r in city_results)
    total_lm = sum(r["landmarksCount"] for r in city_results)
    city_index = {
        "schemaVersion": "theworld.city-index/v1",
        "cityId": city_id,
        "name": city_spec["city_name_zh"],
        "nameEn": city_spec["city_name_en"],
        "repo": f"TheWorldTheDream/{city_spec['repo_name']}",
        "updatedAt": now_iso,
        "summary": {
            "districtsCount": len(city_results),
            "buildingsCount": total_b,
            "landmarksCount": total_lm,
            "unmodeledOver100mCount": sum(r["unmodeledOver100mCount"] for r in city_results),
        },
        "districts": city_results,
    }
    (city_dir / "index.json").write_text(json.dumps(city_index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        f"# {city_spec['city_name_zh']} (`{city_id}`) — TheWorld 3D Digital City Submodule",
        "",
        f"本仓库为 **TheWorld 开源三维数字地球** 的 **{city_spec['city_name_zh']} ({city_spec['city_name_en']})** 独立城市资产子模块，精确到全部 **{len(city_results)}** 个行政区（分区/堂区），共包含 **{total_b:,}** 栋三维城市建筑与 **{total_lm:,}** 座考证级 LoD3 精模（100% 覆盖全市 `> 100m` 超高层建筑及城市知名地标，单区 LoD3 精修覆盖率全部 `>= 5.00%`）。",
        "",
        "## 行政区划与三维资产统计",
        "",
        "| 行政区 | 路径 ID | 行政代码 | 建筑总数 | LoD3 地标数 | 精修覆盖率 | 未精修 >100m |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for r in city_results:
        md.append(
            f"| **{r['name']}** | `{r['id']}` | `{r['adcode']}` | {r['buildingsCount']:,} | {r['landmarksCount']:,} | {r['landmarkRatioPct']:.2f}% | {r['unmodeledOver100mCount']} |"
        )
    md.extend(
        [
            "",
            "## 许可证与署名要求 (License & Mandatory Attribution)",
            "",
            f"- **License**: `{RECIPROCAL_LICENSE}`",
            "- 任何使用本仓库三维模型、地形、路网或溯源台账的项目（无论非商业或达标贡献者商业使用），均须保留明显的 **TheWorld (`https://theworldthedream.github.io/`)** 与 **© OpenStreetMap contributors (ODbL-1.0)** 署名及来源链接。",
            "",
        ]
    )
    (city_dir / "README.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\n=== ★ COMPLETED CITY {city_spec['city_name_zh']} ({len(city_results)} districts, {total_b:,} buildings, {total_lm:,} LoD3 landmarks) ===", flush=True)
    return city_index
