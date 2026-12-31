#!/usr/bin/env python3
"""Build Chongqing's continuous 4 by 10 grid from OSM, Overture and GLO-30.

Run at the repository root after all eight districts. See metro/README.md.
The shared mesh compiler uses one raster and one water model across the grid.
"""
import argparse
import json
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely as sh

from build_shanghai_metro_context import (
    assign_districts, build_tile, digest, district_variants, footprint,
    midpoint, partition, raster_grids, read, save, verify,
)
from chongqing_river_surface import RiverSurface
from build_region import LocalENU, RasterGrid

CITY = Path("asia/china/chongqing/chongqing")
METRO = CITY / "metro"
RAW = Path("raw-sources/chongqing/metro")
COLS, ROWS = 4, 10
# The Grand Theatre lies inside two district viewports. Its owner has to
# remove the original footprint before placing its detailed replacement.
DISTRICTS = ("liangjiang", "nanan", "yuzhong", "banan", "beibei", "dadukou", "jiulongpo", "shapingba")
AUGMENTED = {"banan", "dadukou", "jiulongpo"}
PROFILE = Path("raster/river-profiles.json")


def layer(archive, name):
    key = next(k for k in archive.namelist() if k.endswith(f"/{name}.geojson"))
    return json.loads(archive.read(key))


def district_footprints(raw, buildings):
    """Use the same selected outlines as each district, not an inclusive rectangle.

    The corridor contains additional, non-OSM outlines even inside some
    districts. They must stay in the context if their district did not build them.
    """
    keys, hashes = {}, {}
    for slug in DISTRICTS:
        suffix = "-merged" if slug in AUGMENTED else ""
        path = raw.parents[1] / slug / "osm" / f"{slug}{suffix}.zip"
        with zipfile.ZipFile(path) as archive:
            outlines = layer(archive, "building")["features"]
        for feature in outlines:
            key = footprint(feature)
            if feature != buildings.get(key):
                raise ValueError(f"District/corridor mismatch for {slug}: {key}")
        hashes[slug] = digest(path)
        keys[slug] = list(map(footprint, outlines))
    return keys, hashes


def bridge_decks(districts):
    decks = {}
    for slug in ("yuzhong", *DISTRICTS):
        for key, deck in districts[slug].get("roadDecks", {}).items():
            previous = decks.setdefault(key, deck)
            if any(previous.get(k) != deck.get(k) for k in ("start", "end", "altM")):
                raise ValueError(f"District bridge elevations disagree on {key}")
    return decks


def apply_stadium_grading(raw, ground):
    """Transfer the Banan infield correction without resampling any other posts."""
    base = raw.parents[1] / "banan/raster"
    original = base / "ground.json"
    corrected = base / "ground-venues.json"
    record = read(corrected)
    before, after = RasterGrid(read(original)), RasterGrid(record)
    if before.sample_bounds != after.sample_bounds or before.arr.shape != after.arr.shape:
        raise ValueError("Banan grading cannot change the source grid")
    for grid in (ground, before):
        w, s, e, n = grid.sample_bounds
        if not np.allclose([(e - w) * 3600, (n - s) * 3600], [grid.w, grid.h], rtol=0, atol=1e-6):
            raise ValueError("Expected native 1 arcsecond Copernicus lattice")
    # North-to-south row order. sampleBounds includes the filtering halo.
    dx = (before.sample_bounds[0] - ground.sample_bounds[0]) * 3600
    dy = (ground.sample_bounds[3] - before.sample_bounds[3]) * 3600
    col, row = round(dx), round(dy)
    window = ground.arr[row:row+before.h, col:col+before.w]
    if max(abs(dx-col), abs(dy-row)) > 1e-6 or not np.array_equal(window, before.arr):
        raise ValueError("Banan district does not align with the city source raster")
    changed = before.arr != after.arr
    if (changed.sum() != record["siteGrading"]["changedSamples"]
            or not np.all(after.arr[changed] < before.arr[changed])):
        raise ValueError("Unexpected stadium grading delta")
    window[changed] = after.arr[changed]
    venue = next(m for m in read(CITY / "banan/landmarks/registry.json")["landmarks"] if m["id"] == "banan-stadium")
    # The 59 m flat portion and 40 m half-straight are also used by the
    # district's generator. Explicit rim edges avoid bridging over the field
    # when the city LOD coarsens its otherwise unaltered terrain lattice.
    oval = {"center": [venue["lon"], venue["lat"]], "localOffsetXZ": [-2.5, -2.5],
            "radiusM": 59, "halfStraightM": 40,
            "ceilingM": round(record["siteGrading"]["infieldDatumM"] - .45, 3)}
    return {**record["siteGrading"], "generator": "pipeline/build_chongqing_banan.py",
            "terrainBreakline": oval,
            "sourceSHA256": digest(original), "gradedSHA256": digest(corrected),
            "reference": "banan/building/banan-stadium.json", "tile": "r9c1",
            "maxLoweringM": round(float(np.max(before.arr - after.arr)), 4),
            "cityPostChanges": [[row + int(y), col + int(x), round(float(after.arr[y,x]), 4)]
                                for y, x in np.argwhere(changed)],
            "columns": ["rowFromNorthZeroBased", "columnFromWestZeroBased", "elevationEGM2008M"]}


def make_surface(raw, grids, water):
    dem, ground, cover = grids
    return RiverSurface(raw.parent / PROFILE, features=water, dem=dem, ground=ground, cover=cover)


def init_worker(raw, water, decks):
    # Initialise GEOS spatial indices and the 53 km raster just once per process.
    global worker_grids, worker_water, worker_roads, worker_grading
    worker_grids = raster_grids(raw)
    worker_grading = apply_stadium_grading(raw, worker_grids[1])
    worker_water = make_surface(raw, worker_grids, water)
    worker_roads = {"roadDecks": decks, "waterLevelM": worker_water.confluence_level}


def compile_tile(tile, style_path):
    grades = []
    if tile["id"] == worker_grading["tile"]:
        oval = worker_grading["terrainBreakline"]
        origin = midpoint(tile["bounds"])
        frame = LocalENU(origin["lon"], origin["lat"])
        x, z = np.add(frame.to_xz(*oval["center"]), oval["localOffsetXZ"])
        d = oval["halfStraightM"]
        footprint = sh.LineString([(x, z - d), (x, z + d)]).buffer(oval["radiusM"], quad_segs=24)
        grades.append((footprint, oval["ceilingM"]))
    return build_tile(tile, worker_grids, style_path, city=CITY, level=worker_water.level,
                      road_config=worker_roads, match_lod_edges=True, site_grades=grades)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--verify", action="store_true", help="Check GLB contents, hashes and internal seams")
    args = parser.parse_args()
    if args.verify:
        return verify(CITY, cols=COLS, rows=ROWS, variable_water=True, match_lod_edges=True)
    raw = args.raw
    grids = raster_grids(raw)
    grading = apply_stadium_grading(raw, grids[1])
    bounds = grids[0].bounds
    with zipfile.ZipFile(raw / "corridor.zip") as archive:
        source = layer(archive, "building")
        roads = layer(archive, "road")["features"]
        water = layer(archive, "water")["features"]
    buildings = {footprint(f): f for f in source["features"]}
    if len(buildings) != len(source["features"]):
        raise ValueError("Duplicate source footprint")
    keys, core_hashes = district_footprints(raw, buildings)
    districts = {slug: read(CITY / slug / "manifest.json") for slug in DISTRICTS}
    owners, kept, removed, overlaps, styles = assign_districts(
        buildings, districts, city=CITY, district_keys=keys)
    decks = bridge_decks(districts)
    style_path = raw / "district-styles.json"
    save(style_path, {"overrides": styles})
    (METRO / "districts").mkdir(parents=True, exist_ok=True)
    variants = district_variants(raw, kept, districts, removed, grids, city=CITY)
    # The streaming viewer can show core massing before its detailed district
    # arrives. That fallback must use the same district ownership as the mid GLB.
    for slug, entry in variants.items():
        low = METRO / "districts" / f"{slug}-low.glb"
        low.write_bytes((raw / low.name).read_bytes())
        entry["buildings"]["low"] = "../" + low.relative_to(CITY).as_posix()
    parts = partition(bounds, buildings, owners, roads, water, cols=COLS, rows=ROWS)
    with ProcessPoolExecutor(max_workers=args.jobs, initializer=init_worker, initargs=(raw, water, decks)) as pool:
        tasks = [pool.submit(compile_tile, tile, style_path) for tile in parts]
        tiles = [t.result() for t in tasks]
    surface = make_surface(raw, grids, water)
    totals, heights = Counter(), Counter()
    for tile in tiles:
        stats = tile["stats"]
        totals.update({k: stats[k] for k in ("buildingsCount", "contextBuildingsCount", "inputFootprints")})
        heights.update(stats["heightSources"])
    if totals["inputFootprints"] != len(buildings) or totals["buildingsCount"] != totals["contextBuildingsCount"] + len(owners):
        raise ValueError("District and context totals disagree")
    counts = [m["stats"] for m in districts.values()]
    totals.update({"districtFootprints": len(owners), "districtDuplicatesRemoved": len(overlaps),
                   "districtBuildingsMidCount": sum(c["buildingsMidCount"] for c in counts) - len(overlaps),
                   "landmarksCount": sum(c["landmarksCount"] for c in counts),
                   "landmarkCutouts": sum(c["landmarkCutouts"] for c in counts),
                   "roadWaysClipped": len(roads), "waterPolygons": len(water)})
    core = districts["yuzhong"]
    spawns = dict(core["spawnPoints"])
    spawns["overview"] = {"name": "朝天门上空望向两江交汇", "lon": 106.594, "lat": 29.575,
                          "altM": 880, "headingDeg": 238, "pitchDeg": -17, "distanceM": 2000}
    paths = {f"metro/districts/{slug}-{lod}.glb" for slug in variants for lod in ("low", "mid")}
    for tile in tiles:
        for entry in tile["layers"].values():
            paths.update(entry.values() if isinstance(entry, dict) else [entry])
    artifacts = {uri: {"bytes": (CITY / uri).stat().st_size, "sha256": digest(CITY / uri)}
                 for uri in sorted(paths)}
    attribution = [dict(ref) for ref in districts["dadukou"]["attribution"]]
    attribution[3].update(
        subsetSHA256=digest(raw.parent / "overture/city466.parquet"),
        notes="Overture buildings, partition 00466, [106.41,29.37,106.61,29.85]. "
              "Only East Asian Buildings within 250 m of district views or 300 m of the Yangtze "
              "and Jialing river polygons supplement OSM. Exclude overlaps of at least 20% of the "
              "smaller footprint, retain GERS IDs, simplify at 1.5 m. The merged database remains ODbL 1.0.")
    attribution[-1]["notes"] = "Parametric geometry. See each district's building/ directory for photo credits."
    profiles = read(raw.parent / PROFILE)
    water_info = {
        "bounds": profiles["bounds"], "spacingM": profiles["spacingM"],
        "verticalDatum": profiles["verticalDatum"], "method": profiles["method"],
        "profileSHA256": digest(raw.parent / PROFILE), "confluenceM": surface.confluence_level,
        "rivers": profiles["rivers"], "otherBodies": surface.water_bodies,
    }
    save(METRO / "river-profiles.json", water_info)
    ledger = {
        "schemaVersion": "theworld.metro-provenance/v1", "bounds": bounds,
        "compiler": "pipeline/build_chongqing_metro_context.py", "osmTimestamp": source["timestamp"],
        "sources": attribution, "sourceCounts": dict(Counter(k[0] for k in buildings)),
        "groundProcessing": read(raw / "raster/ground.json")["method"],
        "localSiteGrading": grading,
        "roadDecks": decks, "riverProfilesSHA256": digest(METRO / "river-profiles.json"),
        "inputSha256": {p: digest(raw / p) for p in ("corridor.zip", "raster/dem.json", "raster/ground.json",
                                                    "raster/landcover.json")},
        "districtExtractSHA256": core_hashes,
        "districtBuildingLedgers": [f"{slug}/building/index.json" for slug in DISTRICTS],
        "method": "Keep entire outlines by source type, ID and centroid. Compare district extracts to city "
                  "features exactly. Retain each shared outline in the first district only. Verify no "
                  "landmark replacements are lost. Intersect roads and water with the 4 by 10 tile grid "
                  "and sample a common terrain raster and river model across the grid.",
        "districtPriority": list(DISTRICTS), "districtVariants": variants, "excludedCopies": dict(removed),
        "excludedFootprints": overlaps, "below18SquareMetres": [f for t in tiles for f in t.pop("belowMinimumArea")],
        "stats": dict(totals), "artifacts": artifacts,
    }
    save(METRO / "provenance.json", ledger)
    manifest = {
        "schemaVersion": "theworld.metro/v1", "buildId": "metro-" + digest(METRO / "provenance.json")[:12],
        "id": CITY.as_posix(), "name": "重庆中心城区 · 两江四岸", "nameEn": "Chongqing Urban Core",
        "adcode": "500000", "description": "沿长江北上，经朝天门转入嘉陵江，越过沙坪坝群山，沿江抵达北碚。",
        "origin": midpoint(bounds), "bounds": bounds, "coordinateSystem": core["coordinateSystem"],
        "waterLevelM": surface.confluence_level, "riverProfiles": "metro/river-profiles.json",
        "lighting": core["lighting"], "spawnPoints": spawns,
        "streaming": {"radiusM": 7200, "districtRadiusM": 5600, "maxTiles": 10, "maxDistricts": 4},
        "districts": [m["id"] for m in districts.values()], "districtLayers": variants,
        "contextTiles": tiles, "provenance": "metro/provenance.json",
        "stats": {**totals, "heightSources": dict(heights),
                  "maxBuildingHeightM": max(t["stats"]["maxBuildingHeightM"] for t in tiles),
                  "elevationRangeM": [round(float(fn(grids[1].arr)), 3) for fn in (np.min, np.max)],
                  "contextBytes": sum(v["bytes"] for v in artifacts.values())},
        "license": core["license"], "attribution": attribution,
    }
    save(CITY / "metro.json", manifest)
    print(manifest["stats"])


if __name__ == "__main__":
    main()
