#!/usr/bin/env python3
"""Compile continuous San Francisco and Sydney city context from open geo sources.

Run at repository root after the regional compilers and provenance sync. The city
extract and each district extract must derive from the very same GIS inventory.
See each metro README for source commands. Use --plan to inspect a candidate grid
without requiring raster or district assets, and --verify for a read-only audit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import (
    LocalENU, _clean_ring, _iter_polygons, _parse_height, _ring_signed_area_xz,
    build_buildings_lods, triangulate_polygon_xz,
)
from build_shanghai_metro_context import (
    MeshENU, build_tile, digest, footprint, inspect_mesh, midpoint, partition, raster_grids,
    read, save, verify,
)
from export_shanghai_metro import export_metro

CITIES = {
    "san-francisco": {
        "path": "north-america/united-states/california/san-francisco",
        "name": "旧金山 · 金门湾与市中心", "nameEn": "San Francisco Bay and Urban Core",
        "description": "连接金门大桥、渔人码头、九曲花街、渡轮大厦和真实金融区百米塔楼群，保留旧金山山地、海湾及市政广场。",
        "districts": ("civic-plaza", "pier-39", "ferry-building", "golden-gate-south",
                      "salesforce-transbay", "transamerica", "lombard-street", "montgomery-market",
                      "yerba-buena", "rincon-hill", "union-square", "market-van-ness", "russian-hill"),
        "bounds": (-122.49, 37.735, -122.38, 37.835), "waterLevelM": .969, "cols": 6,
        # An extended north row contains San Francisco Bay and the bridge's
        # north approach, whilst each cell also contains real city geography.
        "rowEdges": (37.735, 37.746, 37.757, 37.768, 37.779, 37.790, 37.835),
        "streaming": {"radiusM": 5500, "districtRadiusM": 4500, "maxTiles": 10, "maxDistricts": 12},
        "overview": {"name": "旧金山湾 · Salesforce 与 Transamerica 金融区天际线", "lon": -122.3857,
                     "lat": 37.7903, "altM": 400, "headingDeg": 282, "pitchDeg": -12, "distanceM": 1320},
        "spawnDistrict": "ferry-building",
    },
    "sydney": {
        "path": "oceania/australia/new-south-wales/sydney",
        "name": "悉尼 · 杰克逊港与市中心", "nameEn": "Sydney Harbour and Central City",
        "description": "连接悉尼海港大桥两岸、歌剧院与环形码头、市中心高层楼群、达令港、大学及市区东部山坡的连续地形和建筑。",
        "districts": ("circular-quay-east", "the-rocks-waterfront", "martin-place", "town-hall",
                      "barangaroo-south", "darling-harbour", "milsons-point", "kirribilli-point",
                      "north-sydney-cbd", "millers-point-grosvenor", "circular-quay-west-bridge-street",
                      "west-wynyard", "australia-square-wynyard", "east-bridge-chifley", "king-street-north",
                      "sussex-kent-towers", "pitt-street-sydney-tower", "bathurst-street", "world-square-liverpool",
                      "hyde-park-south", "darling-square-haymarket", "capitol-sydney-central", "central-park-uts",
                      "central-station-atlassian", "darlinghurst-west", "darlinghurst-horizon", "kings-cross-elan"),
        "bounds": (151.185, -33.886, 151.233, -33.834), "waterLevelM": .03, "cols": 4,
        "rows": 4,
        "streaming": {"radiusM": 4500, "districtRadiusM": 4000, "maxTiles": 12, "maxDistricts": 24},
        "overview": {"name": "悉尼港 · 歌剧院、海港大桥与市中心天际线", "lon": 151.2225,
                     "lat": -33.846, "altM": 385, "headingDeg": 225, "pitchDeg": -10.2, "distanceM": 1700},
        "spawnDistrict": "circular-quay-east",
    },
}
MINIMUM_AREA = .1


def layer(archive, name):
    key = next(k for k in archive.namelist() if k.endswith(f"/{name}.geojson"))
    return json.loads(archive.read(key))


def archive_path(raw):
    for path in (raw / "osm/metro.zip", raw / "osm.zip"):
        if path.is_file():
            return path
    raise FileNotFoundError(f"City OSM archive missing in {raw}")


def normalize(feature):
    geom = feature["geometry"]
    if geom["type"] == "Polygon":
        return feature
    if geom["type"] == "MultiPolygon" and len(geom["coordinates"]) == 1:
        # DataSF represents its individual physical outlines this way. Do not
        # alter the archived source bytes, centroid or identity in doing so.
        return {**feature, "geometry": {"type": "Polygon", "coordinates": geom["coordinates"][0]}}
    raise ValueError(f"GIS inventory must first split a multipart building into distinct centroids: {footprint(feature)}")


def source_kind(feature):
    p = feature["properties"]
    uid = str(p.get("uid") or p.get("id") or "")
    if p.get("osm_id") is not None:
        return "osm"
    if "/" in uid:
        return uid.split("/", 1)[0]
    return p.get("sourceType") or p.get("osm_type") or "overture"


def exclusion(feature, enu, bounds, min_area=MINIMUM_AREA, styles=None):
    """Mirror the actual compiler's skip conditions and precision.

    Exact archived outline keys survive; only features also skipped by
    build_buildings_lods may be absent from the compiled building count.
    """
    props = feature["properties"]
    btype = str(props.get("building") or "yes").lower()
    name = str(props.get("name") or "").strip()
    override = (styles or {}).get(compiler_id(footprint(feature))) or {}
    above_ground = bool(override.get("includeAboveGround") and override.get("reference"))
    if (props.get("location") == "underground" or props.get("building") == "underground"
            or (str(props.get("layer") or "0").strip().startswith("-") and not above_ground)
            or (str(props.get("level") or "0").strip().startswith("-") and not above_ground)
            or str(props.get("tunnel") or "").strip().lower() in ("yes", "true")):
        return "underground-or-tunnel", None
    if btype == "train_station" and _parse_height(props) is None and not above_ground:
        if not any(k in name for k in ("东站", "南站", "西站", "北站", "火车", "杭州站", "城站", "高铁", "上海")):
            return "compiler-unmeasured-rail-station", None
    if btype == "transportation" and _parse_height(props) is None and not above_ground:
        if len(name) <= 4 or "垂梯" in name or "地铁" in name or re.match(r"^[A-Z]\d?[a-z]?$", name):
            return "compiler-unmeasured-transport-exit", None
    for poly in _iter_polygons(feature["geometry"]):
        outer = poly[0]
        if len(outer) < 4:
            return "incomplete-ring", None
        key = footprint(feature)
        lon, lat = key[2:]
        if not bounds[0] <= lon <= bounds[2] or not bounds[1] <= lat <= bounds[3]:
            return "outside-centroid", None
        min_edge = min(.9, max(.1, math.sqrt(min_area) / 4))
        ring = _clean_ring(outer, enu, min_dist=min_edge)
        if len(ring) < 3:
            return "collapsed-ring", 0.0
        signed_area = _ring_signed_area_xz(ring)
        area = abs(signed_area)
        if area < min_area:
            return "below-minimum-area", round(area, 6)
        if signed_area > 0:
            ring.reverse()
        if not triangulate_polygon_xz(ring):
            return "untriangulatable-ring", round(area, 6)
        return None, None
    return "non-polygon", None


def excluded_record(feature, reason, area=None):
    kind, oid, lon, lat = footprint(feature)
    obj = {"source": source_kind(feature), "sourceType": kind, "id": oid,
           "centroid": [lon, lat], "reason": reason}
    if area is not None:
        obj["areaM2"] = area
    return obj


def read_inventory(raw):
    path = archive_path(raw)
    with zipfile.ZipFile(path) as archive:
        source = layer(archive, "building")
        roads = layer(archive, "road")["features"]
        water = layer(archive, "water")["features"]
    original = {}
    for f in source["features"]:
        key = footprint(f)
        if key in original:
            raise ValueError(f"Duplicate building source key: {key}")
        original[key] = f
    buildings = {key: normalize(f) for key, f in original.items()}
    return path, source, original, buildings, roads, water


def prepare_water_inventory(raw, city_slug, water, buildings):
    """Keep the tidal archive and add visible permanent Sydney inland waters.

    The source GIS retains these features separately because their levels are
    independent of the harbour. Preserve IDs, SHA-256, and every decision.
    """
    if city_slug != "sydney":
        return water, None
    source_path = raw / "inland.geojson"
    source_hash = digest(source_path)
    attribution = read(archive_path(raw).parent / "attribution.json")
    if source_hash != attribution["ancillary"]["inland"]["sha256"]:
        raise ValueError("Sydney inland water sidecar does not match its GIS source ledger")
    candidates = read(source_path)["features"]
    known = sh.union_all([shape(f["geometry"]) for f in water])
    building_records = list(buildings.values())
    building_polygons = [shape(f["geometry"]) for f in building_records]
    tree = sh.STRtree(building_polygons)
    result = list(water)
    records = []
    bounds = CITIES[city_slug]["bounds"]
    clip = sh.box(*bounds)
    centre = midpoint(bounds)
    enu = LocalENU(centre["lon"], centre["lat"])
    area_scale = enu.m_per_lon * enu.m_per_lat
    for f in candidates:
        props = f["properties"]
        original = shape(f["geometry"])
        if not original.is_valid or original.area <= 0:
            raise ValueError(f"Invalid Sydney inland water polygon: {f['id']}")
        p = original.intersection(clip)
        item = {"sourceId": f["id"], "sourceProperties": props,
                "geometrySHA256": hashlib.sha256(original.wkb).hexdigest(),
                "sourceAreaM2": round(original.area * area_scale, 4)}
        if props.get("intermittent") in ("yes", "true") or props.get("seasonal") in ("yes", "true"):
            item["excludedReason"] = "intermittent-or-seasonal-water"
        elif props.get("water") in ("stream", "drain", "river", "canal") or props.get("waterway") in ("stream", "drain", "river", "canal"):
            item["excludedReason"] = "flowing-water-without-level-profile"
        elif props.get("playground") == "splash_pad" or props.get("leisure") == "playground":
            item["excludedReason"] = "operated-water-play-area"
        else:
            covered_by = [i for i in tree.query(p, predicate="intersects")
                          if p.area > 0 and p.intersection(building_polygons[i]).area >= .95 * p.area]
            if covered_by:
                item["excludedReason"] = "water-enclosed-in-building-footprint"
                item["coveringBuildings"] = [list(footprint(building_records[i]))[:2] for i in covered_by]
            else:
                remainder = p.difference(known)
                parts = [g for g in sh.get_parts(remainder) if g.geom_type == "Polygon" and g.area > 0]
                if not parts:
                    item["excludedReason"] = "outside-city-or-overlaps-existing-water"
                else:
                    for g in parts:
                        result.append({"type": "Feature", "properties": {**props, "sourceId": f["id"],
                                                                               "waterSource": "inland"},
                                       "geometry": mapping(g)})
                    item["compiledPolygons"] = len(parts)
                    item["retainedAreaM2"] = round(sum(g.area for g in parts) * area_scale, 4)
                    known = sh.union_all([known, *parts])
        records.append(item)
    audit = {
        "source": "inland.geojson", "sha256": source_hash, "candidateFeatures": len(candidates),
        "retainedFeatures": sum("compiledPolygons" in item for item in records),
        "retainedPolygons": len(result)-len(water), "tidalArchivePolygons": len(water),
        "excludedReasons": dict(Counter(item["excludedReason"] for item in records if "excludedReason" in item)),
        "records": records,
        "method": "Keep permanent standing water; exclude seasonal, flowing, operated splash-pad and enclosed building pools. Clip to city and remove overlap with earlier water. Connected bodies receive one plane.",
    }
    return result, audit


def district_sources(raw, city, districts, original):
    """Compare the original source records, then apply district compiler filters."""
    candidates, hashes, excluded = {}, {}, {}
    for slug, m in districts.items():
        folder = raw.parent / slug / "osm"
        path = folder / f"{slug}.zip"
        with zipfile.ZipFile(path) as archive:
            fs = layer(archive, "building")["features"]
        hashes[slug] = digest(path)
        o = m["origin"]
        enu = LocalENU(o["lon"], o["lat"])
        min_area = float(m.get("minimumBuildingAreaM2", MINIMUM_AREA))
        styles = read(city / slug / "building/references/style-overrides.json")["overrides"]
        candidates[slug], excluded[slug] = [], []
        for f in fs:
            key = footprint(f)
            if f != original.get(key):
                raise ValueError(f"District and metro extract differ: {slug} {key}")
            reason, area = exclusion(normalize(f), enu, m["bounds"], min_area, styles)
            if reason:
                excluded[slug].append(excluded_record(f, reason, area))
            else:
                candidates[slug].append(key)
        if len(set(candidates[slug])) != len(candidates[slug]) or len(candidates[slug]) != m["stats"]["buildingsCount"]:
            raise ValueError(f"{slug}: source eligible count {len(candidates[slug])}, compiled {m['stats']['buildingsCount']}")
        expected_id = (city / slug).as_posix()
        if m["id"] != expected_id:
            raise ValueError(f"Incorrect district id for {slug}")
    return candidates, hashes, excluded


def compiler_id(key):
    return str(key[1]).split("/")[-1]


def assign_ownership(city, districts, candidates, buildings):
    owners, kept, overlaps, removed = {}, {}, [], Counter()
    registries, styles = {}, {}
    for slug, m in districts.items():
        folder = city / slug
        registry = read(folder / "landmarks/registry.json")["landmarks"]
        if len(registry) != m["stats"]["landmarksCount"]:
            raise ValueError(f"{slug}: rebuild district after registry changes")
        registries[slug] = registry
        style_file = folder / "building/references/style-overrides.json"
        for oid, style in read(style_file)["overrides"].items():
            styles.setdefault(oid, style)
        hero_ids = {str(oid).split("/")[-1] for lm in registry for oid in lm.get("replacesOsmIds", [])}
        kept[slug] = []
        for key in candidates[slug]:
            if key not in owners:
                owners[key] = slug
                kept[slug].append(buildings[key])
                continue
            if compiler_id(key) in hero_ids:
                raise ValueError(f"Duplicate district ownership would remove a hero: {slug} {key}")
            for lm in registry:
                r = float(lm.get("cutoutRadiusM") or 0)
                if r:
                    frame = LocalENU(lm["lon"], lm["lat"])
                    if math.hypot(*frame.to_xz(*key[2:])) <= r:
                        raise ValueError(f"Duplicate district ownership would remove cutout for {lm['id']}")
            removed[slug] += 1
            overlaps.append({**excluded_record(buildings[key], "district-overlap"),
                             "keptIn": owners[key], "omittedFrom": slug})
    return owners, kept, removed, overlaps, styles, registries


def compile_variants(raw, city, grids, districts, kept, removed):
    """Only overlapping district views need new medium and low assets."""
    dem, ground, cover = grids
    variants = {}
    for slug, count in removed.items():
        m = districts[slug]
        folder = city / slug
        o = m["origin"]
        config = {k: m[k] for k in ("minimumBuildingAreaM2", "cbdBoxes", "scenicBoxes") if k in m}
        config.setdefault("minimumBuildingAreaM2", MINIMUM_AREA)
        out = city / "metro/districts"
        out.mkdir(parents=True, exist_ok=True)
        lo, mid = out / f"{slug}-low.glb", out / f"{slug}-mid.glb"
        _, _, summary = build_buildings_lods(lo, mid, kept[slug], dem, ground.arr, cover,
                                             LocalENU(o["lon"], o["lat"]), m["bounds"],
                                             folder / "landmarks/registry.json",
                                             folder / "building/references/style-overrides.json", config)
        if (summary["buildingsLow"] + count != m["stats"]["buildingsCount"]
                or summary["buildingsMid"] + count != m["stats"]["buildingsMidCount"]
                or summary["landmarkCutouts"] != m["stats"]["landmarkCutouts"]):
            raise ValueError(f"{slug}: overlap variant changes unexpectedly covered footprints")
        variants[slug] = {"buildings": {"low": "../" + lo.relative_to(city).as_posix(),
                                         "mid": "../" + mid.relative_to(city).as_posix()}}
    return variants


def grid_parts(bounds, row_edges, cols, buildings, owners, roads, water):
    """Partition by centroid into complete rectangular tiles; split roads/water.

    Variable latitude bands let the northern all-water portions share a tile
    with their real shore, without dummy buildings or roads.
    """
    w, s, e, n = bounds
    if not np.allclose([row_edges[0], row_edges[-1]], [s, n], atol=1e-9, rtol=0):
        raise ValueError("Grid rows do not cover the city extent")
    if np.any(np.diff(row_edges) <= 0):
        raise ValueError("Non-increasing grid rows")
    bands = [{} for _ in range(len(row_edges) - 1)]
    for key, f in buildings.items():
        y = key[3]
        if not w <= key[2] <= e or not s <= y <= n:
            raise ValueError(f"City source lies outside bounds: {key}")
        j = np.searchsorted(row_edges[1:-1], y, side="right")
        bands[j][key] = f
    parts = []
    for j, band in enumerate(bands):
        tiles = partition([w, row_edges[j], e, row_edges[j + 1]], band, owners, roads, water, cols=cols, rows=1)
        for tile in tiles:
            tile["id"] = f"r{len(bands)-j-1}c{tile['id'].split('c')[-1]}"
        parts.extend(tiles)
    return sorted(parts, key=lambda t: t["id"])


def filter_parts(parts, owners, styles=None):
    filtered = []
    for t in parts:
        o = midpoint(t["bounds"])
        enu = MeshENU(o["lon"], o["lat"])
        full, context, skipped = [], [], []
        for f in t["buildings"]:
            key = footprint(f)
            reason, area = exclusion(f, enu, t["bounds"], styles=styles)
            if reason:
                if key in owners:
                    raise ValueError(f"Metro mesh would omit a compiled district footprint {key}")
                skipped.append(excluded_record(f, reason, area))
            else:
                full.append(f)
                if key not in owners:
                    context.append(f)
        if not full or not context:
            raise ValueError(f"{t['id']}: empty building LOD; use a grid spanning the real shore and context")
        if not t["roads"]:
            raise ValueError(f"{t['id']}: empty road layer; choose a grid containing roads")
        filtered.extend({"tileId": t["id"], **f} for f in skipped)
        t["inputFootprints"] = len(t["buildings"])
        t["excludedFootprints"] = len(skipped)
        t["buildings"], t["outside"] = full, context
    return filtered


def select_grid(cfg, bounds, buildings, owners, roads, water, *, cols_override=None, rows_override=None):
    cols = cols_override or cfg["cols"]
    if rows_override:
        edges = np.linspace(bounds[1], bounds[3], rows_override + 1).tolist()
    elif "rowEdges" in cfg and np.allclose(bounds, cfg["bounds"], atol=1e-9, rtol=0):
        edges = list(cfg["rowEdges"])
    else:
        edges = np.linspace(bounds[1], bounds[3], cfg.get("rows", 4) + 1).tolist()
    if cols < 1 or len(edges) < 2:
        raise ValueError("Need at least one grid row and column")
    # For different harbour shapes, a uniform grid may have an entirely wet
    # cell. Merge the problematic row with the closest neighbouring row. If
    # there is only one row, use fewer columns. No source feature is dropped.
    while True:
        parts = grid_parts(bounds, edges, cols, buildings, owners, roads, water)
        empty = next((t for t in parts if not t["buildings"] or not t["outside"] or not t["roads"]), None)
        if empty is None:
            return cols, edges, parts
        rows = len(edges)-1
        if rows > 1:
            j = rows - int(empty["id"].split("c")[0][1:]) - 1
            if j == 0:
                del edges[1]
            elif j == rows - 1:
                del edges[-2]
            elif edges[j]-edges[j-1] < edges[j+2]-edges[j+1]:
                del edges[j]
            else:
                del edges[j+1]
        elif cols > 1:
            cols -= 1
        else:
            raise ValueError("Cannot compile both real building LODs and roads for this city inventory")


def road_decks(raw, districts, supplied=None):
    decks, hashes = {}, {}
    path = Path(supplied) if supplied else raw / "bridge-road-decks.json"
    for slug, m in districts.items():
        for key, deck in m.get("roadDecks", {}).items():
            old = decks.setdefault(str(key), deck)
            if any(old.get(k) != deck.get(k) for k in ("samples", "start", "end", "altM")):
                raise ValueError(f"Incompatible district bridge deck for {key}")
    if path.is_file():
        hashes[path.relative_to(raw).as_posix() if path.is_relative_to(raw) else str(path)] = digest(path)
        data = read(path)
        for key, deck in data.get("roadDecks", data).items():
            if not isinstance(deck, dict) or not deck.get("source"):
                raise ValueError(f"Invalid measured road deck {key}")
            decks[str(key)] = deck
    elif supplied:
        raise FileNotFoundError(path)
    return decks, hashes


def road_surface_profiles(districts):
    """Keep district-specific surveyed road surfaces on the shared city roads."""
    profiles = {}
    for slug, manifest in districts.items():
        for key, profile in manifest.get("roadSurfaceProfiles", {}).items():
            if not profile.get("source"):
                raise ValueError(f"{slug}: road surface {key} has no source")
            previous = profiles.setdefault(str(key), profile)
            if previous != profile:
                raise ValueError(f"Conflicting district road surface profiles for {key}")
    return profiles


def reviewed_level_heights(review, inventory, buildings, owners):
    """Resolve the original floor-only candidates against the published review.

    Supplement only ownerless, unambiguous whole footprints with a published
    height. A complex containing an excluded tower part cannot be replaced by
    extruding the parent podium to the tower height. Detail districts retain
    their own audited modelling and height records.
    """
    records = review["records"]
    candidates = {row["uid"] for row in inventory["unconfirmedLevelOnly"]}
    reviewed_ids = {uid for row in records for uid in row["sourceIds"]}
    status = Counter(row["status"] for row in records)
    if (len(candidates) != review["sourceCount"] or not candidates <= reviewed_ids
            or len(records) != review["independentSites"]
            or status != {"below-threshold": review["belowThreshold"],
                          "unconfirmed-construction": review["unconfirmedConstruction"],
                          "height-unconfirmed": review["unconfirmedHeight"]}
            or review["additionalConfirmedTowers"]):
        raise ValueError("Level-only candidate review has inconsistent coverage")
    source = {f["properties"].get("uid"): (key, f) for key, f in buildings.items() if key not in owners}
    overrides = {}
    for row in records:
        if row["status"] != "below-threshold" or len(row["sourceIds"]) != 1:
            continue
        uid = row["sourceIds"][0]
        match = source.get(uid)
        if not match:
            continue
        key, feature = match
        props = feature["properties"]
        height = float(row["heightM"])
        if (props.get("height") or props.get("building:levels") != str(row["sourceLevels"])
                or not math.isfinite(height) or not 0 < height < inventory["thresholdM"] or not row.get("source")):
            raise ValueError(f"Reviewed level-only building has incompatible identity or height: {uid}")
        overrides[compiler_id(key)] = {"heightM": height, "heightSource": row["source"], "uid": uid,
                                      "originalLevels": row["sourceLevels"], "reviewedLevelCandidate": True}
    return overrides


def ground_extent_audit(grid, bounds):
    """Describe valid source pixel centres inside the city, excluding its halo."""
    w, s, e, n = bounds
    x0, y0, x1, y1 = grid.sample_bounds
    x = x0 + (np.arange(grid.w) + .5) * (x1 - x0) / grid.w
    y = y1 - (np.arange(grid.h) + .5) * (y1 - y0) / grid.h
    valid = np.isfinite(grid.arr) & (grid.arr != grid.nodata)
    inside = valid & (x[None, :] >= w) & (x[None, :] <= e) & (y[:, None] >= s) & (y[:, None] <= n)
    if not inside.any():
        raise ValueError("No valid terrain pixel centres inside city bounds")
    local = np.where(inside, grid.arr, np.nan)
    def extreme(fn):
        j, i = np.unravel_index(fn(local), local.shape)
        return {"heightM": round(float(local[j, i]), 4), "lon": float(x[i]), "lat": float(y[j]),
                "rasterRow": int(j), "rasterColumn": int(i)}
    return {"method": "Valid pixel centres inside rendered bounds, excluding interpolation halo.",
            "sampleCount": int(inside.sum()), "minimum": extreme(np.nanargmin), "maximum": extreme(np.nanargmax),
            "sampleBounds": grid.sample_bounds,
            "fullSourceRangeIncludingHaloM": [round(float(grid.arr[valid].min()), 4), round(float(grid.arr[valid].max()), 4)]}


def context_encoding_audit(city, artifacts):
    """Link the release comparison only when its optimized assets still match."""
    path = city / "metro/encoding-audit.json"
    if not path.is_file():
        return None
    audit = read(path)
    optimized = hashlib.sha256(json.dumps({k: v["sha256"] for k, v in artifacts.items()},
                                          sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if optimized != audit["optimizedArtifactDigest"]:
        return None
    return {"file": path.relative_to(city).as_posix(), "sha256": digest(path), **audit}


def attributions(raw, districts):
    """Prefer original city data attribution, then add each distinct source.

    Raster files and source metadata may supply additional open data records.
    Keep dataset release, row group hashes, and exact source URLs intact.
    """
    refs, by_key = [], {}
    def insert(ref):
        if not isinstance(ref, dict):
            return
        key = (ref.get("name"), ref.get("license"), ref.get("url"), ref.get("source"))
        if key in by_key:
            for k, value in ref.items():
                by_key[key].setdefault(k, value)
        else:
            item = dict(ref)
            refs.append(item)
            by_key[key] = item
    path = archive_path(raw).parent / "attribution.json"
    if path.is_file():
        data = read(path)
        for ref in data if isinstance(data, list) else data.get("sources", []):
            insert(ref)
    for key in ("dem", "ground", "landcover"):
        data = read(raw / "raster" / f"{key}.json")
        attr = data.get("attribution", [])
        for ref in attr if isinstance(attr, list) else [attr]:
            insert(ref)
    for m in districts.values():
        for ref in m["attribution"]:
            insert(ref)
    if not refs:
        raise ValueError("Metro source attribution is empty")
    return refs


def water_body_levels(water, ground, city_slug, sea_level):
    """Estimate independent SF non-tidal surfaces from the common bare-earth raster.

    Source polygons already combine inlet topology. Some inland ponds and
    reservoir surfaces are much higher than the historic tidal reference.
    Sydney's tidal and inland source geometries remain separately documented.
    """
    polygons = [shape(f["geometry"]) for f in water]
    bay = max(polygons, key=lambda g: g.area)
    w, s, e, n = ground.sample_bounds
    xs = w + (np.arange(ground.w) + .5) * (e-w) / ground.w
    ys = n - (np.arange(ground.h) + .5) * (n-s) / ground.h
    def estimate(polygon):
        bx, by, ex, ey = polygon.bounds
        ix = np.flatnonzero((xs >= bx) & (xs <= ex))
        iy = np.flatnonzero((ys >= by) & (ys <= ey))
        x, y = np.meshgrid(xs[ix], ys[iy])
        mask = sh.contains_xy(polygon, x, y)
        heights = ground.arr[np.ix_(iy, ix)][mask]
        heights = heights[np.isfinite(heights) & (heights != ground.nodata)]
        if not len(heights):
            q = polygon.representative_point()
            # Very small ornamental pools can have no full DTM cell centre.
            heights = np.array([ground.sample(q.x, q.y)])
            sampling = "interpolated interior point"
        else:
            sampling = "all source grid centres inside polygon"
        quartiles = np.percentile(heights, [25, 50, 75])
        return ({"sampling": sampling, "sampleCount": len(heights),
                 "groundSampleQuartilesM": [round(float(v), 3) for v in quartiles]}, float(quartiles[1]))

    records = []
    for index, (feature, polygon) in enumerate(zip(water, polygons)):
        q = polygon.representative_point()
        item = {"sourceIndex": index, "geometrySHA256": hashlib.sha256(polygon.wkb).hexdigest(),
                "representativePoint": [q.x, q.y], "sourceProperties": feature["properties"],
                "surfaceLevelM": sea_level, "method": "historic tidal mean sea level"}
        if city_slug == "san-francisco" and polygon.distance(bay) > .00006:
            samples, med = estimate(polygon)
            item.update(samples)
            # Sea-level pieces can be disconnected by shoreline geometry or
            # the city clipping boundary. The 2.5 m threshold is a documented
            # visual classification, above the NOAA historic high-tide datum.
            if med > 2.5:
                item["surfaceLevelM"] = round(float(med), 3)
                item["method"] = "estimated inland water plane from bare-earth median, water level unmeasured"
        records.append(item)
    if city_slug == "sydney":
        # The Chinese Garden ponds share mapped edges. Assign connected
        # surfaces one level so their union cannot triangulate a false slope.
        tree = sh.STRtree(polygons)
        remaining = set(range(len(polygons)))
        while remaining:
            seed = min(remaining)
            component, queue = {seed}, [seed]
            remaining.remove(seed)
            while queue:
                for k in tree.query(polygons[queue.pop()], predicate="intersects"):
                    if int(k) in remaining:
                        remaining.remove(int(k))
                        component.add(int(k))
                        queue.append(int(k))
            indices = sorted(component)
            inland = [k for k in indices if water[k]["properties"].get("waterSource") == "inland"]
            if not inland:
                continue
            tidal = len(inland) != len(indices)
            if tidal:
                group = {"surfaceLevelM": sea_level, "method": "connected to historic tidal mean sea level"}
            else:
                group, med = estimate(sh.union_all([polygons[k] for k in indices]))
                group.update({"surfaceLevelM": round(med, 3),
                              "method": "estimated connected inland water plane from bare-earth median, water level unmeasured"})
            for k in indices:
                records[k].update(group, connectedSourceIndices=indices)
    return records


class WaterSurface:
    """Lookup original connected water-body levels on shared tile vertices."""

    def __init__(self, features, levels, default):
        self.tree = sh.STRtree([shape(f["geometry"]) for f in features])
        self.levels = np.array([r["surfaceLevelM"] for r in levels])
        self.default = default

    def __call__(self, lons, lats):
        points = sh.points(lons, lats)
        # Account for sub-millimetre float32 serialization of local ENU
        # vertices at the original shoreline boundary.
        indices = self.tree.query_nearest(points, max_distance=1e-7, all_matches=False)
        values = np.full(len(points), self.default, dtype=float)
        values[indices[0]] = self.levels[indices[1]]
        return values


def init_worker(raw, city, level, road_cfg, waters=None, levels=None, context_style=None):
    global worker_grids, worker_city, worker_level, worker_roads, worker_context_style
    worker_grids = raster_grids(raw)
    worker_city, worker_level, worker_roads = city, level, road_cfg
    worker_context_style = context_style
    if levels and any(r["surfaceLevelM"] != level for r in levels):
        worker_level = WaterSurface(waters, levels, level)


def build_part(tile, styles):
    config = {"minimumBuildingAreaM2": MINIMUM_AREA}
    if worker_context_style:
        config["cityContext"] = worker_context_style
    site_grades = []
    profiles = worker_roads.get("roadSurfaceProfiles", {})
    for feature in tile["roads"]:
        profile = profiles.get(str(feature["properties"].get("osm_id"))) or {}
        if profile.get("type") == "sf-lombard-brick":
            from sf_lombard_road import terrain_grade_profiles
            origin = midpoint(tile["bounds"])
            enu = LocalENU(origin["lon"], origin["lat"])
            site_grades.extend(terrain_grade_profiles(feature["geometry"]["coordinates"], enu, profile))
    result = build_tile(tile, worker_grids, styles, city=worker_city, level=worker_level,
                        road_config=worker_roads, match_lod_edges=True,
                        building_config=config,
                        preserve_ground_banks=True, site_grades=site_grades)
    # Any additional filter here signals a difference between this worker and
    # the preflight; do not allow it to silently change the inclusion ledger.
    if result.pop("belowMinimumArea"):
        raise ValueError(f"Unexpected worker filtering at {tile['id']}")
    if result["stats"]["buildingsCount"] != len(tile["buildings"]):
        raise ValueError(f"Worker building count differs at {tile['id']}")
    result["stats"]["inputFootprints"] = tile["inputFootprints"]
    result["stats"]["excludedFootprints"] = tile["excludedFootprints"]
    return result


def counts_towards_buildings(lm):
    return (lm.get("countsTowardBuildingCoverage") is not False
            and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"})


def verify_outputs(city):
    m = read(city / "metro.json")
    grid = m["tileGrid"]
    ledger = read(city / m["provenance"])
    for slug, old in ledger.get("districtStyleSHA256", {}).items():
        if digest(city / slug / "building/references/style-overrides.json") != old:
            raise ValueError(f"{slug}: district source styles changed after metropolitan compilation")
    inventory = ledger.get("tallBuildingInventory")
    if inventory and digest(city / inventory["file"]) != inventory["sha256"]:
        raise ValueError("Tall-building inventory changed after metropolitan compilation")
    level_review = ledger.get("tallBuildingLevelReview")
    if level_review:
        if digest(city / level_review["file"]) != level_review["sha256"]:
            raise ValueError("Level-only building review changed after metropolitan compilation")
        for key, reference in (("tallBuildingsLevelOnlyReviewedSourceCount", "sourceCount"),
                               ("tallBuildingsLevelOnlyReviewedSiteCount", "independentSites"),
                               ("tallBuildingsLevelOnlyExcludedBelowThresholdCount", "belowThreshold"),
                               ("tallBuildingsLevelOnlyPendingConstructionCount", "unconfirmedConstruction"),
                               ("tallBuildingsUnconfirmedLevelOnlyCount", "unconfirmedHeight")):
            if m["stats"].get(key) != level_review[reference] or ledger["stats"].get(key) != level_review[reference]:
                raise ValueError(f"Level-only review summary mismatch for {key}")
    ground_extent = ledger.get("groundExtent")
    if ground_extent and m["stats"]["elevationRangeM"] != [ground_extent[k]["heightM"] for k in ("minimum", "maximum")]:
        raise ValueError("City elevation range differs from its in-bounds terrain audit")
    encoding = ledger.get("contextEncodingAudit")
    if encoding and context_encoding_audit(city, ledger["artifacts"]) != encoding:
        raise ValueError("Context encoding comparison changed or no longer matches the delivered GLBs")
    levels = sorted({r["surfaceLevelM"] for r in ledger.get("waterBodies", [])} | {m["waterLevelM"]})
    verify(city, cols=grid["cols"], rows=grid["rows"], match_lod_edges=True, variable_water=len(levels) > 1)
    for t in m["contextTiles"]:
        uri = t["layers"].get("water")
        if uri:
            pos, _ = inspect_mesh(city / uri, ledger["artifacts"][uri])
            actual = np.unique(pos[:, 1])
            if any(min(abs(float(z)-a) for a in levels) > .0001 for z in actual):
                raise ValueError(f"{uri}: water height absent from source-plane ledger")
    export_metro(city, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", choices=CITIES, default="san-francisco")
    parser.add_argument("--raw", type=Path, help="Override raw city metro directory")
    parser.add_argument("--district", action="append", help="Detailed district slug, repeat to override defaults")
    parser.add_argument("--cols", type=int)
    parser.add_argument("--rows", type=int)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--road-decks", type=Path, help="Measured bridge road deck JSON")
    parser.add_argument("--plan", action="store_true", help="Inspect candidate tile extents and input footprint counts only")
    parser.add_argument("--verify", action="store_true", help="Audit serialized GLBs, seams, native transforms, and hashes")
    args = parser.parse_args()
    cfg = CITIES[args.city]
    city = Path(cfg["path"])
    raw = args.raw or Path("raw-sources") / args.city / "metro"
    if args.verify:
        return verify_outputs(city)
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    path, source, original, buildings, roads, water = read_inventory(raw)
    archive_water_count = len(water)
    water, inland_water_audit = prepare_water_inventory(raw, args.city, water, buildings)
    if args.plan:
        cols, edges, parts = select_grid(cfg, cfg["bounds"], buildings, {}, roads, water,
                                         cols_override=args.cols, rows_override=args.rows)
        print(json.dumps({"city": args.city, "cols": cols, "rowEdges": edges,
                          **({"inlandWater": {k: v for k, v in inland_water_audit.items() if k != "records"}}
                             if inland_water_audit else {}),
                          "tiles": [{"id": t["id"], "bounds": t["bounds"], "buildingCount": len(t["buildings"]),
                                     "roadSegments": len(t["roads"]), "waterPolygons": len(t["water"])} for t in parts]}, indent=2))
        return
    grids = raster_grids(raw)
    bounds = grids[0].bounds
    districts = {slug: read(city / slug / "manifest.json") for slug in (args.district or cfg["districts"])}
    style_hashes = {slug: digest(city / slug / "building/references/style-overrides.json") for slug in districts}
    for slug, m in districts.items():
        if not np.isclose(m.get("waterLevelM"), cfg["waterLevelM"], rtol=0, atol=1e-6):
            raise ValueError(f"Water level disagrees for {slug}")
        if m["coordinateSystem"] != next(iter(districts.values()))["coordinateSystem"]:
            raise ValueError(f"Coordinate datum or frame disagree for {slug}")
        if any(a < b or c > d for a, b, c, d in zip(m["bounds"][:2], bounds[:2], m["bounds"][2:], bounds[2:])):
            raise ValueError(f"District is outside city bounds: {slug}")
    candidates, core_hashes, district_excluded = district_sources(raw, city, districts, original)
    owners, kept, removed, overlaps, district_styles, registries = assign_ownership(city, districts, candidates, buildings)
    tall_inventory_file = city / "tall-building-inventory.json"
    tall_inventory = read(tall_inventory_file) if tall_inventory_file.is_file() else None
    tall_inventory_sha = digest(tall_inventory_file) if tall_inventory else None
    level_review_file = city / "tall-building-level-review.json"
    level_review = read(level_review_file) if level_review_file.is_file() else None
    level_review_sha = digest(level_review_file) if level_review else None
    reviewed_levels = reviewed_level_heights(level_review, tall_inventory, buildings, owners) if level_review else {}
    if tall_inventory:
        rank_counts = Counter(lm["tallBuildingRank"] for registry in registries.values() for lm in registry if "tallBuildingRank" in lm)
        expected = {tower["rank"] for tower in tall_inventory["buildings"]}
        if set(rank_counts) != expected or any(n != 1 for n in rank_counts.values()):
            raise ValueError(f"Tall inventory incomplete or duplicated: missing {sorted(expected-set(rank_counts))}, duplicated {[k for k,v in rank_counts.items() if v != 1]}")
    cols, edges, parts = select_grid(cfg, bounds, buildings, owners, roads, water,
                                     cols_override=args.cols, rows_override=args.rows)
    filtered = filter_parts(parts, owners, district_styles)
    print(f"{args.city}: {cols}x{len(edges)-1} tiles, {len(buildings):,} input footprints, "
          f"{len(owners):,} owned by districts, {len(filtered):,} compiler exclusions", flush=True)
    heightfile = path.parent / "height-overrides.json"
    supplemental_file = path.parent / "supplemental-heights.json"
    reviewed_height_file = path.parent / "reviewed-height-overrides.json"
    # The supplemental table was independently matched to buildings without
    # direct OSM height or levels. Validate that invariant against this extract.
    supplemental = read(supplemental_file).get("overrides", {}) if supplemental_file.is_file() else {}
    supplemental_matches = {compiler_id(k): f for k, f in original.items()
                            if source_kind(f) == "osm" and compiler_id(k) in supplemental}
    for oid, item in supplemental.items():
        feature = supplemental_matches.get(oid)
        if not feature or _parse_height(feature["properties"]) is not None or feature["properties"].get("uid") != item["uid"]:
            raise ValueError(f"Supplemental height has incompatible source identity or direct height: {oid}")
    styles = dict(supplemental)
    if heightfile.is_file():
        styles.update(read(heightfile).get("overrides", {}))
    reviewed_heights = read(reviewed_height_file).get("overrides", {}) if reviewed_height_file.is_file() else {}
    styles.update(reviewed_heights)
    styles.update(reviewed_levels)
    for oid, item in district_styles.items():
        styles[oid] = {**styles.get(oid, {}), **item}
    style_path = raw / "district-styles.json"
    save(style_path, {"overrides": styles})
    deck_config, deck_hashes = road_decks(raw, districts, args.road_decks)
    road_cfg = {"roadDecks": deck_config, "waterLevelM": cfg["waterLevelM"]}
    surface_profiles = road_surface_profiles(districts)
    if surface_profiles:
        road_cfg["roadSurfaceProfiles"] = surface_profiles
    variants = compile_variants(raw, city, grids, districts, kept, removed)
    water_levels = water_body_levels(water, grids[1], args.city, cfg["waterLevelM"])
    context_style = args.city
    with ProcessPoolExecutor(max_workers=args.jobs, initializer=init_worker,
                             initargs=(raw, city, cfg["waterLevelM"], road_cfg, water, water_levels, context_style)) as pool:
        tasks = [pool.submit(build_part, t, style_path) for t in parts]
        tiles = [task.result() for task in tasks]
    if any(digest(city / slug / "building/references/style-overrides.json") != old for slug, old in style_hashes.items()):
        raise ValueError("District styles changed during metropolitan compilation")
    if tall_inventory and digest(tall_inventory_file) != tall_inventory_sha:
        raise ValueError("Tall-building source inventory changed during metropolitan compilation")
    if level_review and digest(level_review_file) != level_review_sha:
        raise ValueError("Level-only building review changed during metropolitan compilation")
    totals, heights, context_style_stats = Counter(), Counter(), Counter()
    for tile in tiles:
        s = tile["stats"]
        totals.update({k: s[k] for k in ("inputFootprints", "buildingsCount", "contextBuildingsCount", "excludedFootprints")})
        heights.update(s["heightSources"])
        context_style_stats.update(s.get("contextStyleStats", {}))
    if (totals["inputFootprints"] != len(original) or totals["excludedFootprints"] != len(filtered)
            or totals["buildingsCount"] + len(filtered) != len(original)
            or totals["contextBuildingsCount"] + len(owners) != totals["buildingsCount"]):
        raise ValueError("Context, district ownership and original footprint totals disagree")
    coverage = {}
    counts = [m["stats"] for m in districts.values()]
    for slug, m in districts.items():
        c = m["stats"]
        eligible = sum(counts_towards_buildings(lm) for lm in registries[slug])
        if c.get("landmarkBuildingsCount", eligible) != eligible:
            raise ValueError(f"{slug}: inconsistent building-only landmark count")
        coverage[slug] = {"buildingsCount": c["buildingsCount"], "distinctOwnedFootprints": len(kept[slug]),
                          "landmarksCount": c["landmarksCount"], "landmarkBuildingsCount": eligible,
                          "buildingLandmarkRatio": eligible / c["buildingsCount"]}
    totals.update({"districtFootprints": len(owners), "districtDuplicatesRemoved": len(overlaps),
                   "districtBuildingsMidCount": sum(c["buildingsMidCount"] for c in counts) - len(overlaps),
                   "landmarksCount": sum(c["landmarksCount"] for c in counts),
                   "landmarkBuildingsCount": sum(c["landmarkBuildingsCount"] for c in coverage.values()),
                   "landmarkCutouts": sum(c["landmarkCutouts"] for c in counts),
                   "roadWaysClipped": len(roads), "waterPolygons": len(water)})
    if tall_inventory:
        totals.update({"tallBuildingsCount": tall_inventory["count"], "tallBuildingsModeledCount": len(rank_counts)})
        if "completedCount" in tall_inventory:
            totals.update({"tallBuildingsCompletedCount": tall_inventory["completedCount"],
                           "tallBuildingsToppedOutCount": tall_inventory["toppedOutCount"]})
        if "unconfirmedLevelOnly" in tall_inventory:
            totals["tallBuildingsUnconfirmedLevelOnlyCount"] = len(tall_inventory["unconfirmedLevelOnly"])
    if level_review:
        totals.update({"tallBuildingsLevelOnlyReviewedSourceCount": level_review["sourceCount"],
                       "tallBuildingsLevelOnlyReviewedSiteCount": level_review["independentSites"],
                       "tallBuildingsLevelOnlyExcludedBelowThresholdCount": level_review["belowThreshold"],
                       "tallBuildingsLevelOnlyPendingConstructionCount": level_review["unconfirmedConstruction"],
                       "tallBuildingsLevelOnlyContextHeightCorrectionsCount": len(reviewed_levels)})
        totals["tallBuildingsUnconfirmedLevelOnlyCount"] = level_review["unconfirmedHeight"]
    if inland_water_audit:
        totals.update({"archiveWaterPolygons": archive_water_count,
                       "inlandWaterPolygons": inland_water_audit["retainedPolygons"]})
    paths = {f"metro/districts/{slug}-{lod}.glb" for slug in variants for lod in ("low", "mid")}
    for tile in tiles:
        for entry in tile["layers"].values():
            paths.update(entry.values() if isinstance(entry, dict) else [entry])
    artifacts = {uri: {"bytes": (city / uri).stat().st_size, "sha256": digest(city / uri)} for uri in sorted(paths)}
    refs = attributions(raw, districts)
    hashes = {str(p.relative_to(raw)): digest(p) for p in [path, style_path,
                *(raw / "raster" / f"{k}.json" for k in ("dem", "ground", "landcover"))]}
    if heightfile.is_file():
        hashes[heightfile.relative_to(raw).as_posix()] = digest(heightfile)
    if supplemental_file.is_file():
        hashes[supplemental_file.relative_to(raw).as_posix()] = digest(supplemental_file)
    if reviewed_height_file.is_file():
        hashes[reviewed_height_file.relative_to(raw).as_posix()] = digest(reviewed_height_file)
    if inland_water_audit:
        hashes["inland.geojson"] = inland_water_audit["sha256"]
    geo_attribution_file = path.parent / "attribution.json"
    geo_attribution = read(geo_attribution_file) if geo_attribution_file.is_file() else {}
    if geo_attribution_file.is_file():
        hashes[geo_attribution_file.relative_to(raw).as_posix()] = digest(geo_attribution_file)
    raster_sources_file = raw / "raster/sources.json"
    if raster_sources_file.is_file():
        hashes["raster/sources.json"] = digest(raw / "raster/sources.json")
    auxiliary_sources = {}
    for name in ("raster-summary.json", "raster-summary-extensions.json", "golden-gate-road-profile.json"):
        file = raw.parent / "planning" / name
        if file.is_file():
            key = f"../planning/{name}"
            hashes[key] = digest(file)
            auxiliary_sources[key] = read(file)
    hashes.update(deck_hashes)
    source_counts = Counter(source_kind(f) for f in original.values())
    active_counts = Counter(source_kind(f) for tile in parts for f in tile["buildings"])
    ground_info = read(raw / "raster/ground.json")
    ground_extent = ground_extent_audit(grids[1], bounds)
    if args.city == "sydney":
        ground_extent["landformReview"] = [
            {"feature": "Captain Cook Graving Dock", "osmId": "way/4333814", "source": "https://www.defence.gov.au/news-events/news/2021-06-22/dry-dock-national-landmark",
             "observation": "The negative city minimum lies on the functioning Garden Island dry dock's excavated floor. Preserve bare-earth measurements; local negative elevation alone neither identifies a raster error nor creates a water polygon."},
            {"feature": "Pyrmont rail corridor", "observation": "Depressed samples coincide with the railway cutting. The existing bare-earth source is retained."},
            {"feature": "Barangaroo Reserve / Merriman Street", "observation": "Several older near-zero and negative ground samples may reflect the former quay. No newer surveyed or authenticated as-built elevation was obtained. These samples are retained with their source uncertainty."},
        ]
    tile_grid = {"cols": cols, "rows": len(edges)-1, "rowEdges": edges}
    report = {
        "schemaVersion": "theworld.metro-provenance/v1", "compiler": "pipeline/build_overseas_metro.py",
        "bounds": bounds, "tileGrid": tile_grid, "osmTimestamp": source.get("timestamp"),
        "sources": refs, "sourceCounts": dict(source_counts), "includedSourceCounts": dict(active_counts),
        "groundProcessing": ground_info.get("method", ground_info.get("processing")),
        "groundExtent": ground_extent,
        "verticalDatum": ground_info.get("verticalDatum"),
        "roadDecks": deck_config, "waterLevelM": cfg["waterLevelM"], "minimumBuildingAreaM2": MINIMUM_AREA,
        "waterBodies": water_levels,
        "waterBodyMethod": ("Tidal mean across the bay; SF detached polygons farther than 0.00006 degrees from the largest bay polygon and with median sampled ground above 2.5 m NAVD88 receive individual estimated planes. Raw water source geometry and terrain heights are retained; the render floor is not bathymetry."
                            if args.city == "san-francisco" else
                            "Port Jackson source polygons share the historic tidal plane. Permanent inland sidecar polygons have independently estimated median bare-earth elevations, with connected component members receiving the same plane. The synthetic render floor is not bathymetry."),
        "inputSha256": hashes, "districtExtractSHA256": core_hashes,
        "districtStyleSHA256": style_hashes,
        "districtBuildingLedgers": [f"{slug}/building/index.json" for slug in districts],
        "districtPriority": list(districts), "districtVariants": variants, "excludedCopies": dict(removed),
        "excludedFootprints": overlaps, "districtCompilerExclusions": district_excluded,
        "compilerExclusions": filtered, "compilerExclusionReasons": dict(Counter(f["reason"] for f in filtered)),
        "districtCoverage": coverage, "stats": dict(totals), "artifacts": artifacts,
        "method": "Retain full building outlines by source type, identifier and centroid. Verify the district "
                  "archives match city geometry and the compiler counts. Keep the first owner of a shared footprint; "
                  "produce overlap variants only as required. Use a common datum-aligned ground grid and clip "
                  "water/road geometry to a rectangular tile grid. Full low includes district outlines; the context "
                  "low-poly mid layer omits them so detailed district mid and hero assets replace them. Record every "
                  "compiler exclusion and preserve original archive checksums.",
    }
    if isinstance(geo_attribution, dict):
        for k in ("selection", "osmRejections", "rawOverture", "rawDataSF", "supplementaryOverture", "supplementalHeights", "retention", "excluded", "ancillary"):
            if k in geo_attribution:
                report.setdefault("geoSourceSelection", {})[k] = geo_attribution[k]
    if raster_sources_file.is_file():
        report["rasterSources"] = read(raster_sources_file)
    if auxiliary_sources:
        report["auxiliarySources"] = auxiliary_sources
    if ground_info.get("pierAdjustments") is not None:
        report["pierAdjustments"] = ground_info["pierAdjustments"]
    if ground_info.get("siteGrade") is not None:
        report["siteGrade"] = ground_info["siteGrade"]
    if ground_info.get("siteGradeAdjustments") is not None:
        report["siteGradeAdjustments"] = ground_info["siteGradeAdjustments"]
    if inland_water_audit:
        report["inlandWaterSource"] = inland_water_audit
    if surface_profiles:
        report["roadSurfaceProfiles"] = surface_profiles
        if any(p.get("type") == "sf-lombard-brick" for p in surface_profiles.values()):
            report["roadSubgrade"] = {"sourceWay": "way/402111597", "method": "Triangulate the two exact measured road half-strips as terrain constraints, interpolate the same road surface facets and set ground 0.15 m below; retain original terrain outside the corridor. Both ground LODs use these same profiles."}
    if context_style:
        sf_references = [
            "https://generalplan.sfplanning.org/I5_Urban_Design.htm",
            "https://archives.sfplanning.org/documents/4976-parkside-statement%20march%202008.pdf",
            "https://sfplanning.s3.amazonaws.com/default/files/Preservation/sunset_survey/PicturesquePeriodRevivalHD.pdf",
        ]
        sydney_references = [
            "https://www.cityofsydney.nsw.gov.au/-/media/corporate/files/publications/development-control-plans/2023/section2-dcp2012_061023.pdf?download=true#page=116",
            "https://apps.environment.nsw.gov.au/dpcheritageapp/ViewHeritageItemDetails.aspx?ID=2423618",
            "https://apps.environment.nsw.gov.au/dpcheritageapp/ViewHeritageItemDetails.aspx?ID=5044993",
            "https://apps.environment.nsw.gov.au/dpcheritageapp/ViewHeritageItemDetails.aspx?ID=5045636",
        ]
        report["contextStyle"] = {
            "profile": context_style, "compiler": "pipeline/sf_context_style.py", "stats": dict(context_style_stats),
            "heightRule": "Only unsupported typology heights of small houses, sheds and workshops are calibrated. Source heights and reference estimates retain their original values.",
            "roofRule": "Explicit OSM gabled, hipped or pyramidal tags generate simple pitched geometry when the footprint is a robust convex quadrilateral and the total height is 4–30m. Roof height is estimated within the recorded total. Untagged and unsupported shapes remain simplified.",
            **({"vertexColorStorage": "glTF normalized RGBA8 for city context low/mid building meshes; positions, normals, UVs and topology retain their original precision"} if context_style == "san-francisco" else {}),
            "colourRule": ("Parse exact OSM facade and roof colour when available. Otherwise use stable-ID selections from Sydney sandstone, rendered brick, slate and corrugated iron palettes. Unguided individual colours are estimates."
                           if context_style == "sydney" else "Parse exact OSM facade colour when available. Otherwise use stable-ID selections from local light residential pastels, masonry, glass and metal palettes, with material/observed facade type when available. Colours of untagged individual houses are estimates."),
            "architecturalReferences": sydney_references if context_style == "sydney" else sf_references,
        }
        if context_style == "san-francisco":
            report["contextStyle"]["vertexColorEncoding"] = {
                "semantic": "COLOR_0", "componentType": 5121, "type": "VEC4", "normalized": True,
                "alpha": 255, "rgbMaximumLinearQuantizationError": .5 / 255,
                "source": "pipeline/gltf_util.py", "formatReference": "https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#meshes-and-materials",
                "method": "Round original linear vertex RGB to nearest unsigned byte and append opaque alpha. Keep positions, normals, UVs and indices at the original precision.",
            }
    if reviewed_heights:
        report["reviewedHeightOverrides"] = reviewed_heights
    if tall_inventory:
        report["tallBuildingInventory"] = {"file": tall_inventory_file.name, "sha256": tall_inventory_sha,
                                           "thresholdM": tall_inventory["thresholdM"], "required": tall_inventory["count"],
                                           "distinctModeled": len(rank_counts)}
    if level_review:
        report["tallBuildingLevelReview"] = {"file": level_review_file.name, "sha256": level_review_sha,
                                              **{k: level_review[k] for k in ("sourceCount", "independentSites", "belowThreshold", "unconfirmedConstruction", "unconfirmedHeight", "additionalConfirmedTowers")},
                                              "contextHeightCorrections": reviewed_levels,
                                              "method": "Retain the original review sidecar byte-for-byte. Use only published heights of reviewed, unambiguous whole footprints outside the detail districts; the detail models and mixed podium/tower parents keep their own audited geometry.",
                                              "arcIndependentCorroboration": ["https://ancr.com.au/wp-content/uploads/project_gallery/arc_by_crown_group.pdf#page=2", "https://oneglobalcapital.com.au/residential/arc/"]}
    if encoding := context_encoding_audit(city, artifacts):
        report["contextEncodingAudit"] = encoding
    metro = city / "metro"
    save(metro / "provenance.json", report)
    core = districts.get(cfg["spawnDistrict"], next(iter(districts.values())))
    spawns = {**core["spawnPoints"], "overview": cfg["overview"]}
    if "lombard-street" in districts:
        spawns["drive"] = districts["lombard-street"]["spawnPoints"]["drive"]
    manifest = {
        "schemaVersion": "theworld.metro/v1", "id": city.as_posix(), "name": cfg["name"], "nameEn": cfg["nameEn"],
        "buildId": "metro-" + digest(metro / "provenance.json")[:12], "description": cfg["description"],
        "origin": midpoint(bounds), "bounds": bounds, "tileGrid": tile_grid,
        "coordinateSystem": core["coordinateSystem"], "waterLevelM": cfg["waterLevelM"],
        "lighting": core.get("lighting", {}), "spawnPoints": spawns, "streaming": cfg["streaming"],
        "districts": [m["id"] for m in districts.values()], "districtLayers": variants, "contextTiles": tiles,
        "provenance": "metro/provenance.json", "license": core["license"], "attribution": refs,
        "stats": {**totals, "heightSources": dict(heights), "districtCoverage": coverage,
                  "cityBuildingLandmarkRatio": totals["landmarkBuildingsCount"] / totals["buildingsCount"],
                  "detailedBuildingLandmarkRatio": totals["landmarkBuildingsCount"] / len(owners),
                  "maxBuildingHeightM": max(t["stats"]["maxBuildingHeightM"] for t in tiles),
                  "elevationRangeM": [ground_extent[k]["heightM"] for k in ("minimum", "maximum")],
                  "contextBytes": sum(a["bytes"] for a in artifacts.values())},
    }
    if context_style:
        manifest["contextStyle"] = context_style
        manifest["stats"]["contextStyleStats"] = dict(context_style_stats)
    if tall_inventory:
        manifest["tallBuildingInventory"] = tall_inventory_file.name
    if level_review:
        manifest["tallBuildingLevelReview"] = level_review_file.name
    save(city / "metro.json", manifest)
    export_metro(city)
    print(manifest["stats"])
    verify_outputs(city)


if __name__ == "__main__":
    main()
