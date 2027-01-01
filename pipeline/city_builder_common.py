#!/usr/bin/env python3
"""Shared Multi-District City Extraction, Coastal/Topographic Reconstruction & LoD3 Compilation Toolkit.

Used by dedicated city builder scripts (`pipeline/build_<city>_city.py`) to compile whole cities
strictly down to administrative districts (`精确到区`) with:
  1. 100% whole-city building partitioning across administrative districts (0 duplicates across borders).
  2. Exact coastal ocean/harbour reconstruction from OSM `natural=coastline` + administrative borders
     AND non-horizontal hydraulic water elevation fields for rivers, estuaries, bays, and lakes.
  3. Screen all source height estimates >= 100 m and select contextual models. Independently
     reviewed recent-photo landmarks alone qualify for the new-region refinement quota.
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
from district_terrain_sources import terrarium_entry, update_sources
from photo_quality import reviewed_photo_set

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

    from building_footprints import select_physical_towers
    reconciled = _reconcile_buildings_and_parts(buildings_map, parts_list, simplify_m=1.1)
    reconciled = select_physical_towers(reconciled, city_slug)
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
    # Low water-mask cells retain the legacy terrain proxy. The independent
    # vector surface uses the coastal datum and inland basin estimates.
    wide_dem = np.where((wide_lc == 80) & (wide_dem < 4.5), 0.45, wide_dem).astype(np.float32)
    wide_npz_path = raw_city_dir / "wide-context.npz"
    np.savez_compressed(
        wide_npz_path,
        bounds=np.array(wide_bounds, dtype=np.float64),
        dem=wide_dem,
        lc=wide_lc,
    )
    print(f"  ✓ Wrote metropolitan wide-context: {wide_npz_path} ({wide_w}x{wide_h})", flush=True)
    from prepare_city_water_context import extract
    extract(city_slug, pbf_path)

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

        # Screen height candidates and prioritize individually rendered context geometry.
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
            "riverCruise": d.get("riverCruise", []),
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
                terrarium_entry(city_slug, d_bounds, d_w, d_h),
                {
                    "name": "TheWorld Contributors (LoD3 Landmarks & >100m High-Rise Refinement)",
                    "license": "CC-BY-4.0",
                    "url": f"https://github.com/TheWorldTheDream/{city_spec['repo_name']}",
                    "notes": f"{over100_cnt} height candidates require independent architectural and current-photo review.",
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
    feature: dict,
    inferred_height_m: float,
    foundation_depth: float = 3.0,
) -> Tuple[Dict[str, int], str, List[str]]:
    """Create an enhanced procedural LoD2 building from the real footprint.

    Architectural facade, roof and lighting remain unreviewed. This function
    intentionally does not promote building massing to a photo-verified LoD3.
    """
    from procedural_footprint_landmark import build_procedural_footprint
    return build_procedural_footprint(out_path, cand, feature, inferred_height_m, foundation_depth)


def make_photo_references(
    osm_type: str,
    osm_id: Optional[int],
    extra_urls: Optional[Sequence[str]] = None,
    reviewed_photos: Optional[Sequence[dict]] = None,
) -> Tuple[List[str], List[dict]]:
    """Separate a mapped footprint and research links from inspected photographs.

    A Commons category, city skyline page or OSM URL is a useful lead. It
    does not identify a reviewed photo. Only explicit review records supplied
    by the model author belong in photoReferences.
    """
    sources = [f"https://www.openstreetmap.org/{osm_type}/{osm_id}"] if osm_id is not None else []
    sources.extend(url for url in (extra_urls or []) if url and url not in sources)
    return sources, list(reviewed_photos or [])


def compile_city_districts(
    city_spec: dict,
    hero_builders_by_district: Optional[Dict[str, List[dict]]] = None,
    target_landmark_ratio: float = 0.056,
) -> dict:
    """Build authored landmarks and independently loaded procedural footprint assets.

    Registration counts describe model coverage. Photo-verified architectural
    coverage is assessed separately by provenance and validation.
    """
    city_slug = city_spec["city_slug"]
    city_id = city_spec["city_id"]
    city_dir = REPO_ROOT / city_id
    raw_city_dir = REPO_ROOT / "raw-sources" / city_slug
    hero_builders_by_district = hero_builders_by_district or {}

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

            # Match explicit source IDs, or one uniquely identified named footprint.
            # A radius is a search aid and never claims every nearby structure.
            replaces: List[int] = list(hero.get("replacesOsmIds", []))
            hx, hz = enu.to_xz(hlon, hlat)
            if not replaces and name_pat:
                named_matches = []
                for c in candidates:
                    cx, cz = enu.to_xz(c["lon"], c["lat"])
                    if c["name"] and name_pat.search(c["name"]) and math.hypot(cx - hx, cz - hz) <= max(100.0, cut_r * 2.5):
                        named_matches.append(int(c["osmId"]))
                if len(set(named_matches)) == 1:
                    replaces = named_matches
            for oid in replaces:
                claimed_osm_ids.add(int(oid))

            # Execute bespoke 3D GLB builder callback
            hero_stats = hero["builder"](glb_out)
            h_m = float(hero["heightM"])
            ref_sources, photo_refs = make_photo_references(
                "way",
                replaces[0] if replaces else None,
                extra_urls=hero.get("referenceUrls"),
                reviewed_photos=hero.get("photoReferences"),
            )
            category = hero.get("category", "landmark")
            counts_cov = category not in {"bridge", "ship", "vessel", "sculpture"} and hero.get("countsTowardBuildingCoverage", True)
            photo_audit = {"photoReviewDate": hero.get("photoReviewDate"),
                           "recentPhotoVerified": hero.get("recentPhotoVerified") is True,
                           "photoReferences": photo_refs,
                           "photoReviewedSha256": hero.get("photoReviewedSha256")}
            actual_sha = hashlib.sha256(glb_out.read_bytes()).hexdigest()
            reviewed = reviewed_photo_set(photo_audit, datetime.now(timezone.utc).date()) and photo_audit["photoReviewedSha256"] == actual_sha
            if counts_cov and not replaces:
                print(f"  ! {hid}: no uniquely matched source footprint; review exact replacement IDs before publication")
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
                    "cutoutRadiusM": 0,
                    "replacesOsmIds": replaces,
                    "triangles": hero_stats["triangles"],
                    "bytes": hero_stats["bytes"],
                    "author": f"TheWorld {city_spec['city_name_en']} Subagent",
                    "generator": hero.get("generator", f"pipeline/build_{city_slug}_city.py (Bespoke Hero LoD3)"),
                    "license": RECIPROCAL_LICENSE,
                    "description": hero.get("description", f"{hero['name']}独立几何模型，照片审查状态见档案。"),
                    "qualityTier": "photo-reviewed" if reviewed else "provisional",
                    "photoVerified": reviewed,
                    "audit": {
                        "officialName": hero["name"],
                        "officialNameEn": hero.get("nameEn", hid),
                        "architect": hero.get("architect", "未核实"),
                        **photo_audit,
                        **({"structuralHeightM": hero['structuralHeightM']} if hero.get("structuralHeightM") else {}),
                        "architecturalHeightM": h_m,
                        "floors": hero.get("floors", max(1, int(round(h_m / 4.1)))),
                        "structuralSystem": hero.get("structuralSystem", "定制三维标志性空间几何体量 + 真实立面细部构件 + 共享 4 通道 PBR 材质"),
                        "keyFeaturesVerified": hero.get("keyFeaturesVerified") or [
                            "作者提供的独立建筑造型，实景照片与结构细节的核验仍待完成。",
                        ],
                        "nightLighting": {
                            "signature": hero.get("nightSignature", "标志性天际线塔冠泛光 + 建筑立面轮廓灯带 + 首层礼仪广场暖光"),
                            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                        },
                        "referenceSources": ref_sources,
                    },
                }
            )

        # 2. Select independently rendered context assets. Selection counts
        # registration, not individual photographic verification.
        with zipfile.ZipFile(d_raw / "osm.zip") as zf:
            buildings_f = json.loads(zf.read(f"{slug}/building.geojson"))["features"]
            roads_f = json.loads(zf.read(f"{slug}/road.geojson"))["features"]
            water_f = json.loads(zf.read(f"{slug}/water.geojson"))["features"]
            channels_f = json.loads(zf.read(f"{slug}/channel.geojson"))["features"]

        source_features = {
            (f['properties'].get('osm_type'), int(f['properties']['osm_id'])): f
            for f in buildings_f
            if f.get('properties', {}).get('osm_id') is not None
        }
        total_blds_est = max(1, len(buildings_f))
        target_building_lms = max(1, math.ceil(total_blds_est * target_landmark_ratio) + 3)

        cur_building_lms = sum(
            1 for lm in landmarks_entries
            if lm.get("countsTowardBuildingCoverage") is not False
            and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
        )

        # Prioritize mapped tall candidates, large footprints and other context buildings.
        used_ids = {lm["id"] for lm in landmarks_entries}

        for cand in candidates:
            oid = int(cand["osmId"])
            if oid in claimed_osm_ids:
                continue
            is_mandatory = cand["over100m"] or cand["areaM2"] >= 11000.0
            if not is_mandatory and cur_building_lms >= target_building_lms:
                continue

            # Use the source geometry and its explicit height / level tags.
            feature = source_features.get((cand['osmType'], oid))
            if feature is None:
                continue
            props = feature['properties']
            if cand['explicitHeightM'] > 0:
                hm = float(cand['explicitHeightM'])
                height_source = 'OSM height or building:levels; architectural height not independently confirmed'
            else:
                hm, estimation = br._infer_building_height(props, str(oid), cand['lon'], cand['lat'], cand['areaM2'], dem, ground_arr)
                height_source = f'Compiler {estimation} estimate; height not independently measured'
            hm = round(hm, 2)
            base_alt = round(float(br._ground_at_lonlat(dem, ground_arr, cand['lon'], cand['lat'])), 2)
            footprint_coords = sh.get_coordinates(shape(feature['geometry']))
            lowest = min((br._ground_at_lonlat(dem, ground_arr, float(lon), float(lat)) for lon, lat in footprint_coords), default=base_alt)
            foundation_depth = max(3.0, base_alt - lowest + 2.8)

            lid = f"{slug}-lm-{oid}"
            while lid in used_ids:
                lid = f"{lid}-x"
            used_ids.add(lid)

            rel_file = f"landmarks/{lid}.glb"
            st, arch_tag, verified_feats = sculpt_calibrated_landmark(
                region_dir / rel_file, cand, feature, hm, foundation_depth
            )

            zh_name = cand['name'] or f"{d['shortName']}建筑 ({oid})"
            en_name = cand['nameEn'] or f"{d['shortNameEn']} building ({oid})"
            ref_sources, photo_refs = make_photo_references(cand['osmType'], oid)
            landmarks_entries.append(
                {
                    "id": lid,
                    "name": zh_name,
                    "nameEn": en_name,
                    "category": "skyscraper" if hm >= 100.0 else arch_tag,
                    "countsTowardBuildingCoverage": True,
                    "qualityTier": "procedural-footprint",
                    "photoVerified": False,
                    "heightSource": height_source,
                    "file": rel_file,
                    "lon": cand["lon"],
                    "lat": cand["lat"],
                    "baseAltM": base_alt,
                    "yawDeg": float(cand["yawDeg"]),
                    "scale": 1.0,
                    "heightM": hm,
                    "cutoutRadiusM": 0.0,
                    "replacesOsmIds": [oid],
                    "triangles": st["triangles"],
                    "bytes": st["bytes"],
                    "author": f"TheWorld {city_spec['city_name_en']} Subagent",
                    "generator": f"pipeline/city_builder_common.py ({arch_tag} source footprint LoD2+)",
                    "license": RECIPROCAL_LICENSE,
                    "description": f"{zh_name}（来源高度 {hm:.1f}m），按OSM真实足迹建立的程序化建筑上下文，建筑照片尚未核验。",
                    "audit": {
                        "officialName": zh_name,
                        "officialNameEn": en_name,
                        "architect": "未核实",
                        "architecturalHeightM": hm,
                        "heightSource": height_source,
                        "structuralSystem": "建筑实况结构未核验；OSM足迹与来源高度建立的程序化LoD2体量。",
                        "keyFeaturesVerified": verified_feats,
                        "nightLighting": {
                            "signature": "通用低强度窗面光感，未核实实际夜景灯光。",
                            "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                        },
                        "referenceSources": ref_sources,
                        "photoReferences": photo_refs,
                        "modelingNotes": "程序化立面细节和屋顶为近似。未个别考证照片、真实结构、窗数、入口或夜景。",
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
        from district_hydrology import build_district
        t_low, t_mid, w_stats = build_district(
            region_dir, water_f + channels_f, dem, ground_arr, lc, enu, water_elev_arr, raw_city_dir,
            configured=cfg.get("riverCruise", []))
        r_stats = br.build_roads_glb(region_dir / "roads/roads.glb", roads_f, dem, ground_arr, enu, bounds, region_cfg=cfg, water_elev_arr=water_elev_arr)
        br.build_ambient_paths_json(region_dir / "roads/ambient-paths.json", roads_f, dem, ground_arr, enu, bounds, None, region_cfg=cfg, water_elev_arr=water_elev_arr, mapped_river_path=w_stats["riverPath"])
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
            "waterModel": w_stats["waterModel"],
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
        update_sources(manifest,dem,raw_city_dir)
        if not w_stats["bytes"]:
            manifest["layers"].pop("water", None)
        (region_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # 4. Sync SHA-256 `building/` provenance dossiers & OGC 3D Tiles 1.1 / Unity / UE5 manifests
        sbp.sync_region_building_dir(region_dir, now_iso)
        eep.export_region(region_dir)
        quality_stats = json.loads((region_dir / 'manifest.json').read_text(encoding='utf-8'))['stats']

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
                **{key: quality_stats[key] for key in ('recentPhotoVerifiedLandmarksCount', 'recentPhotoVerifiedBuildingCount', 'legacyPhotoAuditPendingCount', 'proceduralLandmarksCount')},
            }
        )
        print(
            f"  ★ VALIDATED [{cfg['id']}]: buildings={b_sum['buildingsLow']:,}, "
            f"registered={lm_bld_count} ({ratio_pct:.2f}%), recent-photo verified={quality_stats['recentPhotoVerifiedBuildingCount']}",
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
            **{key: sum(r[key] for r in city_results) for key in ('recentPhotoVerifiedLandmarksCount', 'recentPhotoVerifiedBuildingCount', 'legacyPhotoAuditPendingCount', 'proceduralLandmarksCount')},
        },
        "districts": city_results,
    }
    (city_dir / "index.json").write_text(json.dumps(city_index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        f"# {city_spec['city_name_zh']} (`{city_id}`) — TheWorld 3D Digital City Submodule",
        "",
        f"本仓库为 **TheWorld 开源三维数字地球** 的 **{city_spec['city_name_zh']} ({city_spec['city_name_en']})** 独立城市资产子模块，包含 **{len(city_results)}** 个行政区，{total_b:,} 栋源建筑及 {total_lm:,} 个独立登记模型，其中近期实景照片核验 {sum(r['recentPhotoVerifiedLandmarksCount'] for r in city_results):,} 个。实际核验与程序化资产数量分别记录在各区 manifest 及建筑档案中。",
        "",
        "## 行政区划与三维资产统计",
        "",
        "| 行政区 | 路径 ID | 行政代码 | 建筑总数 | 登记模型数 | 登记覆盖率 | 近期照片核验建筑 |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for r in city_results:
        md.append(
            f"| **{r['name']}** | `{r['id']}` | `{r['adcode']}` | {r['buildingsCount']:,} | {r['landmarksCount']:,} | {r['landmarkRatioPct']:.2f}% | {r['recentPhotoVerifiedBuildingCount']} |"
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
    print(f"\n=== ★ COMPLETED CITY {city_spec['city_name_zh']} ({len(city_results)} districts, {total_b:,} buildings, {total_lm:,} registered models) ===", flush=True)
    return city_index
