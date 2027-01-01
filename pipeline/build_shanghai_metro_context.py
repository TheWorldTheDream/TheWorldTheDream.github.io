#!/usr/bin/env python3
"""Build continuous Shanghai context from a single OSM extract and co-registered rasters.

Run from the repository root after the eight district builds. See metro/README.md.
Requires NumPy and Shapely >=2.1, just like build_region.py --ground-json.
"""
import argparse
import hashlib
import json
import struct
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import (LocalENU, RasterGrid, _clean_ring, _ring_signed_area_xz,
                          build_buildings_lods, build_roads_glb)
from vector_shoreline import build_banks

CITY = Path("asia/china/shanghai/shanghai")
METRO = CITY / "metro"
RAW = Path("raw-sources/shanghai/metro")
# Stable priority for overlapping views of the Bund and North Bund.
DISTRICTS = ("hongkou", "huangpu", "pudong", "changning", "jingan", "putuo", "xuhui", "yangpu")
LEVEL = 0.0
SIZE = 3


class MeshENU(LocalENU):
    """Ear-clip with the same precision as the serialized GLB.

    Near-collinear roof corners can change their winding when converted to
    float32 *after* triangulation. Evaluate geometric predicates on the exact
    stored coordinates, using double-precision arithmetic.
    """
    def to_xz(self, lon, lat):
        x, z = super().to_xz(lon, lat)
        return float(np.float32(x)), float(np.float32(z))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def midpoint(bounds):
    w, s, e, n = bounds
    return {"lon": (w + e) / 2, "lat": (s + n) / 2, "altM": 0}


def footprint(f):
    # A tagged building or relation can contain several detached tower shafts.
    p = f["properties"]
    return (p.get("osm_type", "overture"), p.get("osm_id") or p["id"],
            p["centroidLon"], p["centroidLat"])


def raster_grids(raw):
    dem, ground, cover = (RasterGrid(read(raw / "raster" / f"{k}.json")) for k in ("dem", "ground", "landcover"))
    if not (dem.bounds == ground.bounds == cover.bounds and dem.arr.shape == ground.arr.shape == cover.arr.shape):
        raise ValueError("Expected aligned DSM, ground and WorldCover grids")
    return dem, ground, cover


def assign_districts(buildings, districts, *, city=CITY, district_keys=None):
    """Use explicit district extracts if core sources differ from the city layer."""
    owners, kept, removed, overlaps, styles = {}, {}, Counter(), [], {}
    for slug, manifest in districts.items():
        folder = city / slug
        w, s, e, n = manifest["bounds"]
        candidates = (district_keys[slug] if district_keys is not None else
                      [key for key in buildings if w <= key[2] <= e and s <= key[3] <= n])
        if len(set(candidates)) != len(candidates) or len(candidates) != manifest["stats"]["buildingsCount"]:
            raise ValueError(f"{slug}: city extract disagrees with district count, check source versions")
        registry = read(folder / "landmarks/registry.json")
        if len(registry["landmarks"]) != manifest["stats"]["landmarksCount"]:
            raise ValueError(f"{slug}: district must be rebuilt after editing landmarks")
        heroes = {str(oid) for lm in registry["landmarks"] for oid in lm.get("replacesOsmIds", [])}
        district_styles = read(folder / "building/references/style-overrides.json")["overrides"]
        for oid, style in district_styles.items():
            styles.setdefault(oid, style)
        kept[slug] = []
        for key in candidates:
            if key not in owners:
                owners[key] = slug
                kept[slug].append(buildings[key])
                continue
            kind, oid, x, y = key
            if str(oid) in heroes:
                raise ValueError(f"Overlap removes a landmark in {slug}: {kind}/{oid}")
            removed[slug] += 1
            overlaps.append({"osm": f"{kind}/{oid}", "centroid": [x, y],
                             "keptIn": owners[key], "omittedFrom": slug})
    return owners, kept, removed, overlaps, styles


def district_variants(raw, kept, districts, removed, grids, *, city=CITY, building_config=None):
    """Compile the non-overlapping subsets without changing district GLBs or hashes."""
    dem, ground, cover = grids
    variants = {}
    for slug, count in removed.items():
        folder, manifest = city / slug, districts[slug]
        o = manifest["origin"]
        cfg = folder / "region-config.json"
        out = city / "metro" / "districts" / f"{slug}-mid.glb"
        _, _, stats = build_buildings_lods(
            raw / f"{slug}-low.glb", out, kept[slug], dem, ground.arr, cover,
            LocalENU(o["lon"], o["lat"]), manifest["bounds"], folder / "landmarks/registry.json",
            folder / "building/references/style-overrides.json",
            {**(read(cfg) if cfg.exists() else {}), **(building_config or {})})
        expected = manifest["stats"]
        skipped_cutouts = expected["landmarkCutouts"] - stats["landmarkCutouts"]
        # An overlap may already have been removed by a landmark's radius.
        # Explicit replaced IDs are independently protected by assign_districts.
        if (not 0 <= skipped_cutouts <= count or
                stats["buildingsMid"] + count - skipped_cutouts != expected["buildingsMidCount"] or
                stats["buildingsLow"] + count != expected["buildingsCount"]):
            raise ValueError(f"{slug}: variant lost a cutout or a building: {stats}, expected mid {expected['buildingsMidCount']} minus {count}, cutouts {expected['landmarkCutouts']}")
        variants[slug] = {"buildings": {"mid": "../" + out.relative_to(city).as_posix()}}
        if building_config:
            variants[slug]["stats"] = {"buildingsMidCount": stats["buildingsMid"], "landmarkCutouts": stats["landmarkCutouts"]}
    return variants


def partition(bounds, buildings, owners, roads, water, *, cols=SIZE, rows=SIZE):
    w, s, e, n = bounds
    xs, ys = np.linspace(w, e, cols + 1), np.linspace(s, n, rows + 1)
    tiles = {}
    for j in range(rows):
        for i in range(cols):
            tiles[i, j] = {
                "id": f"r{rows-j-1}c{i}",
                "bounds": [xs[i], ys[j], xs[i + 1], ys[j + 1]],
                "buildings": [], "outside": [], "roads": [], "water": [],
            }
    for key, f in buildings.items():
        x, y = key[2:]
        if not (w <= x <= e and s <= y <= n):
            raise ValueError(f"Footprint outside metro raster: {key}")
        # Half-open interior tiles. Keep complete polygons across all boundaries.
        tile = tiles[np.searchsorted(xs[1:-1], x, side="right"), np.searchsorted(ys[1:-1], y, side="right")]
        tile["buildings"].append(f)
        if key not in owners:
            tile["outside"].append(f)
    for layer, features, kind in (("roads", roads, "LineString"), ("water", water, "Polygon")):
        shapes = [shape(f["geometry"]) for f in features]
        tree = sh.STRtree(shapes)
        for tile in tiles.values():
            clip = sh.box(*tile["bounds"])
            for k in sorted(tree.query(clip)):
                geom = shapes[k]
                if clip.covers(geom):
                    tile[layer].append(features[k])
                elif clip.intersects(geom):
                    for part in sh.get_parts(clip.intersection(geom)):
                        if part.geom_type == kind and not part.is_empty:
                            tile[layer].append({**features[k], "geometry": mapping(part)})
    return sorted(tiles.values(), key=lambda t: t["id"])


def build_tile(tile, grids, styles, *, city=CITY, level=LEVEL, road_config=None, match_lod_edges=False,
               site_grades=(), building_config=None, preserve_ground_banks=False):
    dem, ground, cover = grids
    name, bounds = tile["id"], tile["bounds"]
    origin = midpoint(bounds)
    enu = LocalENU(origin["lon"], origin["lat"])
    out = city / "metro" / name
    for layer in ("terrain", "water", "roads", "buildings"):
        (out / layer).mkdir(parents=True, exist_ok=True)
    # The mesh extent is local, but elevations and land-cover come from the
    # same full grid on both sides of every internal tile boundary.
    surface = SimpleNamespace(bounds=bounds, sample=ground.sample)
    # Per-tile simplification can discard the end of a narrow inlet on just
    # one side of an internal boundary. Keep the original bank vertices here.
    _, _, water = build_banks(out, tile["water"], enu, surface, cover, level, simplify_m=0,
                              match_lod_edges=match_lod_edges, site_grades=site_grades,
                              preserve_ground_banks=preserve_ground_banks)
    road_path = out / "roads/roads.glb"
    road = build_roads_glb(road_path, tile["roads"], dem, ground.arr, enu, bounds, road_config)

    mesh_enu = MeshENU(enu.lon0, enu.lat0)

    def massing(path, subset):
        glb, _, summary = build_buildings_lods(
            path, None, subset, dem, ground.arr, cover, mesh_enu, bounds,
            out / "landmarks/registry.json", styles, region_cfg=building_config, low_only=True)
        return summary, glb

    low, mid = out / "buildings/low.glb", out / "buildings/mid.glb"
    full, full_glb = massing(low, tile["buildings"])
    if len(tile["outside"]) == len(tile["buildings"]):
        mid, context, context_glb = low, full, full_glb
    else:
        context, context_glb = massing(mid, tile["outside"])
    if full["buildingsLow"] - context["buildingsLow"] != len(tile["buildings"]) - len(tile["outside"]):
        raise ValueError(f"{name}: incomplete district coverage")
    filtered = []
    if full["buildingsLow"] != len(tile["buildings"]):
        min_area = (building_config or {}).get("minimumBuildingAreaM2", 18.0)
        min_edge = min(0.9, max(0.1, float(np.sqrt(min_area)) / 4))
        for f in tile["buildings"]:
            ring = _clean_ring(f["geometry"]["coordinates"][0], mesh_enu, min_dist=min_edge)
            area = abs(_ring_signed_area_xz(ring))
            if area < min_area:
                kind, oid, x, y = footprint(f)
                filtered.append({"osm": f"{kind}/{oid}", "centroid": [x, y], "areaM2": round(area, 3)})
        if full["buildingsLow"] + len(filtered) != len(tile["buildings"]):
            raise ValueError(f"{name}: unexpected missing footprint")
    prefix = out.relative_to(city).as_posix()
    layers = {
        "terrain": {lod: f"{prefix}/terrain/terrain-{lod}.glb" for lod in ("low", "mid")},
        "roads": road_path.relative_to(city).as_posix(),
        "buildings": {"low": low.relative_to(city).as_posix(), "mid": mid.relative_to(city).as_posix()},
    }
    if water["bytes"]:
        layers["water"] = f"{prefix}/water/water.glb"
    stats = {"inputFootprints": len(tile["buildings"]), "buildingsCount": full["buildingsLow"],
             "contextBuildingsCount": context["buildingsLow"], "roadSegments": len(tile["roads"]),
             "heightSources": full["heightSources"], "maxBuildingHeightM": full["maxHeightM"],
             "triangles": {"low": full_glb["triangles"], "mid": context_glb["triangles"],
                           "roads": road["triangles"], "water": water["triangles"]}}
    if "contextStyleStats" in full:
        stats["contextStyleStats"] = full["contextStyleStats"]
    print(name, stats, flush=True)
    return {"id": name, "bounds": bounds, "origin": origin, "layers": layers, "stats": stats,
            "belowMinimumArea": filtered}


def inspect_mesh(path, checksum):
    """Inspect uncompressed, tightly packed GLBs emitted by gltf_util.write_glb."""
    data = path.read_bytes()
    if len(data) != checksum["bytes"] or hashlib.sha256(data).hexdigest() != checksum["sha256"]:
        raise ValueError(f"{path}: stale provenance")
    magic, version, size, length = struct.unpack_from("<4sIII", data)
    if (magic, version, size) != (b"glTF", 2, len(data)):
        raise ValueError(f"{path}: invalid GLB header")
    gltf = json.loads(data[20:20 + length])
    for image in gltf.get("images", []):
        if "bufferView" in image:
            # The one procedural red-brick road surface is generated from
            # original pixels and verified against its deterministic source.
            # All other context textures must use the shared material library.
            if path.parent.name != "roads" or image.get("name") != "sf_lombard_red_brick_albedo" or image.get("mimeType") != "image/png":
                raise ValueError(f"{path}: unexpected embedded context texture")
            from sf_lombard_road import brick_texture
            view = gltf["bufferViews"][image["bufferView"]]
            offset = 28 + length + view["byteOffset"]
            if data[offset:offset + view["byteLength"]] != brick_texture():
                raise ValueError(f"{path}: brick texture differs from original procedural source")
            continue
        texture = (path.parent / image["uri"]).resolve()
        if not texture.is_file() or not texture.is_relative_to(Path("materials").resolve()):
            raise ValueError(f"{path}: missing shared material {texture}")

    def array(index, semantic=None):
        acc = gltf["accessors"][index]
        view = gltf["bufferViews"][acc["bufferView"]]
        offset = 28 + length + view["byteOffset"] + acc.get("byteOffset", 0)
        component = acc["componentType"]
        dtype = np.dtype({5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[component])
        ar = np.frombuffer(data, dtype=dtype, count=view["byteLength"] // dtype.itemsize, offset=offset)
        if not np.isfinite(ar).all():
            raise ValueError(f"{path}: non-finite data in accessor {index}")
        ar = ar.reshape(acc["count"], -1)
        if component == 5123 and (semantic is not None or acc["type"] != "SCALAR" or np.any(ar == 65535)):
            raise ValueError(f"{path}: invalid unsigned-short index buffer")
        if component == 5121:
            if semantic != "COLOR_0" or acc["type"] != "VEC4" or not acc.get("normalized") or ar.shape[1] != 4 or np.any(ar[:, 3] != 255):
                raise ValueError(f"{path}: invalid normalized RGBA8 context vertex colour")
            ar = ar.astype(np.float32) / 255
        return ar

    positions, count = [], 0
    for primitive in gltf["meshes"][0]["primitives"]:
        attrs = {name: array(i, name) for name, i in primitive["attributes"].items()}
        xyz, normals = attrs["POSITION"], attrs["NORMAL"]
        indices = array(primitive["indices"]).reshape(-1, 3)
        if indices.max() >= len(xyz) or any(len(a) != len(xyz) for a in attrs.values()):
            raise ValueError(f"{path}: mismatched attribute or index count")
        if not np.allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-5):
            raise ValueError(f"{path}: non-unit normals")
        a, b, c = xyz[indices].transpose(1, 0, 2)
        faces = np.cross(b - a, c - a)
        if np.any(np.linalg.norm(faces, axis=1) < 1e-7):
            raise ValueError(f"{path}: degenerate triangles")
        if np.any(np.einsum("ij,ikj->ik", faces, normals[indices]) < 0):
            raise ValueError(f"{path}: inconsistent vertex normals")
        count += len(indices)
        positions.append(xyz)
    return np.concatenate(positions), count


def verify(city_dir=CITY, *, cols=SIZE, rows=SIZE, variable_water=False, match_lod_edges=False, context_only=False):
    """Verify committed bytes, then compare both sides of every shared bank and terrain edge."""
    manifest = read(city_dir / "metro.json")
    ledger = read(city_dir / manifest["provenance"])
    origin = manifest["origin"]
    city = LocalENU(origin["lon"], origin["lat"])
    surfaces, triangles, overlays = {}, 0, 0
    for uri, checksum in ledger["artifacts"].items():
        if context_only and not uri.startswith("metro/"):
            # District transport overlays carry independent native geometry
            # and material audits (including original procedural textures).
            # Their exact bytes still belong to the metropolitan ledger.
            overlay = city_dir / uri
            if overlay.stat().st_size != checksum["bytes"] or digest(overlay) != checksum["sha256"]:
                raise ValueError(f"{overlay}: stale overlay provenance")
            overlays += 1
            continue
        vertices, count = inspect_mesh(city_dir / uri, checksum)
        triangles += count
        if "/terrain/" in uri or "/water/" in uri:
            surfaces[uri] = vertices.astype(float)

    # The viewer translates into city ENU and rescales both horizontal axes.
    # Use the serialized coordinates, not the source raster or original OSM.
    edges = {}
    for tile in manifest["contextTiles"]:
        o, layers = tile["origin"], tile["layers"]
        local = LocalENU(o["lon"], o["lat"])
        ox, oz = city.to_xz(local.lon0, local.lat0)
        scale = [city.m_per_lon / local.m_per_lon, 1, city.m_per_lat / local.m_per_lat]
        w, s, e, n = tile["bounds"]
        for kind, uri in {**layers["terrain"], "water": layers.get("water")}.items():
            pos = surfaces[uri] * scale + [ox, 0, oz] if uri else np.empty((0, 3))
            if kind == "water" and not variable_water and not np.allclose(pos[:, 1], manifest["waterLevelM"], atol=1e-6, rtol=0):
                raise ValueError(f"{uri}: non-planar water")
            for side, segment in enumerate(((w, s, w, n), (w, s, e, s), (e, s, e, n), (w, n, e, n))):
                axis = 0 if side % 2 == 0 else 2
                boundary = city.to_xz(*segment[:2])[axis // 2]
                points = np.unique(pos[np.abs(pos[:, axis] - boundary) < .001], axis=0)
                edges.setdefault((kind, segment), []).append(points)

    # Every low/mid transition must also work when only one side of a
    # streaming boundary has received its detailed mesh.
    if match_lod_edges:
        for (kind, segment), low in list(edges.items()):
            if kind == "low" and len(low) == 2:
                mid = edges["mid", segment]
                edges["low-mid", segment] = [low[0], mid[1]]
                edges["mid-low", segment] = [mid[0], low[1]]
    checked, max_gap = 0, 0.0
    for (kind, segment), sides in edges.items():
        if len(sides) == 1:
            continue  # Outer boundary of the entire city.
        a, b = sides
        checked += 1
        if len(a) != len(b) or (kind != "water" and not len(a)):
            raise ValueError(f"{kind} {segment}: different edge counts {len(a)} vs {len(b)}")
        if not len(a):
            continue
        distances = np.linalg.norm(a[:, None] - b[None, :], axis=2)
        gap = max(distances.min(axis=0).max(), distances.min(axis=1).max())
        if gap > .001:
            raise ValueError(f"{kind} {segment}: seam mismatch of {gap:.6f} m")
        max_gap = max(max_gap, gap)
    if checked != (5 if match_lod_edges else 3) * (cols * (rows - 1) + rows * (cols - 1)):
        raise ValueError("Missing shared edges in the metro grid")
    print(f"Verified {len(ledger['artifacts']) - overlays} context GLBs, {triangles:,} triangles, "
          f"{checked} shared edges. Largest mismatch: {1000 * max_gap:.4f} mm."
          + (f" Verified {overlays} district overlay hashes." if overlays else ""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--verify", action="store_true", help="Check output geometry and seams without raw data")
    args = parser.parse_args()
    if args.verify:
        return verify()
    raw = args.raw
    grids = raster_grids(raw)
    bounds = grids[0].bounds
    with zipfile.ZipFile(raw / "osm.zip") as archive:
        def layer(k):
            path = next(name for name in archive.namelist() if name.endswith(f"/{k}.geojson"))
            return json.loads(archive.read(path))
        source = layer("building")
        roads, water = layer("road")["features"], layer("water")["features"]
    buildings = {footprint(f): f for f in source["features"]}
    if len(buildings) != len(source["features"]):
        raise ValueError("Duplicate OSM footprints in metro archive")
    districts = {slug: read(CITY / slug / "manifest.json") for slug in DISTRICTS}
    owners, kept, removed, overlaps, styles = assign_districts(buildings, districts)
    style_path = raw / "district-styles.json"
    save(style_path, {"overrides": styles})
    (METRO / "districts").mkdir(parents=True, exist_ok=True)
    variants = district_variants(raw, kept, districts, removed, grids)
    parts = partition(bounds, buildings, owners, roads, water)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        tasks = [pool.submit(build_tile, tile, grids, style_path) for tile in parts]
        tiles = [task.result() for task in tasks]
    totals = Counter()
    heights = Counter()
    for t in tiles:
        stats = t["stats"]
        totals.update({k: stats[k] for k in ("buildingsCount", "contextBuildingsCount", "inputFootprints")})
        heights.update(stats["heightSources"])
    if totals["inputFootprints"] != len(buildings) or totals["buildingsCount"] != totals["contextBuildingsCount"] + len(owners):
        raise ValueError("City partition does not match district and context totals")
    counts = [m["stats"] for m in districts.values()]
    totals.update({"districtFootprints": len(owners), "districtDuplicatesRemoved": len(overlaps),
                   "districtBuildingsMidCount": sum(c["buildingsMidCount"] for c in counts) - len(overlaps),
                   "landmarksCount": sum(c["landmarksCount"] for c in counts),
                   "landmarkCutouts": sum(c["landmarkCutouts"] for c in counts),
                   "roadWaysClipped": len(roads), "waterPolygons": len(water)})
    pudong = districts["pudong"]
    spawns = dict(pudong["spawnPoints"])
    spawns["overview"] = {"name": "从外滩上空望向陆家嘴与北外滩", "lon": 121.472, "lat": 31.233,
                          "altM": 715, "headingDeg": 75, "pitchDeg": -15, "distanceM": 2300}
    spawns["drone"] = {"name": "从外滩飞越黄浦江，望向陆家嘴", "lon": 121.4847, "lat": 31.239,
                       "altM": 330, "headingDeg": 98, "pitchDeg": -4, "endLon": 121.495,
                       "endLat": 31.23775, "endAltM": 265}
    # Include each referenced artifact once, even where both LODs use the same path.
    paths = {f"metro/districts/{slug}-mid.glb" for slug in variants}
    for tile in tiles:
        for entry in tile["layers"].values():
            paths.update(entry.values() if isinstance(entry, dict) else [entry])
    artifacts = {uri: {"bytes": (CITY / uri).stat().st_size, "sha256": digest(CITY / uri)}
                 for uri in sorted(paths)}
    attribution = [dict(ref) for ref in pudong["attribution"]]
    attribution[0]["notes"] = (
        f"Geofabrik Shanghai, {source['timestamp']}. WGS84 footprints, surface roads, water polygons "
        "and Huangpu / Suzhou Creek centerlines. Derived database under ODbL 1.0. See metro/README.md."
    )
    attribution[-1]["notes"] = (
        "Original parametric geometry. See each district's building/ directory for photo credits "
        "and metro/provenance.json for tile checksums and deduplication."
    )
    ledger = {
        "schemaVersion": "theworld.metro-provenance/v1", "bounds": bounds,
        "compiler": "pipeline/build_shanghai_metro_context.py", "osmTimestamp": source["timestamp"],
        "sources": attribution,
        "groundProcessing": read(raw / "raster/ground.json")["processing"],
        "inputSha256": {p: digest(raw / p) for p in ("osm.zip", "raster/dem.json", "raster/ground.json",
                                                    "raster/landcover.json")},
        "districtBuildingLedgers": [f"{slug}/building/index.json" for slug in DISTRICTS],
        "method": "Assign complete OSM polygons by type, ID and centroid. Resolve overlapping district views "
                  "in priority order. Keep distinct parts of the same OSM object at distinct centroids. "
                  "Verify district counts, unchanged landmark cutout counts and no removed replacement IDs. "
                  "Clip road centerlines and water polygons to each grid cell. Sample one shared ground grid.",
        "districtPriority": list(DISTRICTS), "districtVariants": variants, "excludedCopies": dict(removed),
        "excludedFootprints": overlaps, "below18SquareMetres": [f for t in tiles for f in t.pop("belowMinimumArea")],
        "stats": dict(totals), "artifacts": artifacts,
    }
    save(METRO / "provenance.json", ledger)
    manifest = {
        "schemaVersion": "theworld.metro/v1", "buildId": "metro-" + digest(METRO / "provenance.json")[:12],
        "id": CITY.as_posix(), "name": "上海市中心城区 · 黄浦江与苏州河", "nameEn": "Central Shanghai",
        "adcode": "310000", "description": "从徐汇滨江到杨浦大桥，经外滩和陆家嘴，沿苏州河西行至中山公园。",
        "origin": midpoint(bounds), "bounds": bounds, "coordinateSystem": pudong["coordinateSystem"],
        "waterLevelM": LEVEL, "lighting": pudong["lighting"], "spawnPoints": spawns,
        "districts": [m["id"] for m in districts.values()], "districtLayers": variants,
        "contextTiles": tiles, "provenance": "metro/provenance.json",
        "stats": {**totals, "heightSources": dict(heights),
                  "maxBuildingHeightM": max(c["maxBuildingHeightM"] for c in counts),
                  "elevationRangeM": [round(float(fn(grids[1].arr)), 3) for fn in (np.min, np.max)],
                  "contextBytes": sum(v["bytes"] for v in artifacts.values())},
        "license": pudong["license"], "attribution": attribution,
    }
    save(CITY / "metro.json", manifest)
    print(manifest["stats"])


if __name__ == "__main__":
    main()
