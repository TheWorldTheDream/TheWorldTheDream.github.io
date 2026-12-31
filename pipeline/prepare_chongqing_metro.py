#!/usr/bin/env python3
"""Build full and river-corridor Chongqing context inputs, before district cutouts.

Run from the repository root with NumPy, Shapely 2.2, Osmium 4.4 and PyArrow 27.0.0.
  python3 pipeline/prepare_chongqing_metro.py --cache
  python3 pipeline/prepare_chongqing_metro.py

Geofabrik: see prepare_chongqing_osm.py for the pinned PBF, license and digest.
Overture Maps buildings 2026-12-16.0, ODbL 1.0: see prepare_chongqing_overture.py
for attribution, selection and conflict handling. Use --partition for offline
reconstruction after the release rotates out of S3. No generalization of roads
or riverbanks. Only building outlines receive the 1.5 m simplification.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow.fs as fs
import pyarrow.parquet as pq
import shapely as sh
from shapely.geometry import shape

from prepare_chongqing_osm import PBF, SHA256, TIMESTAMP
from prepare_chongqing_overture import GROUPS, KEY, ROOT, select, supplement, write_attribution
from prepare_pudong_osm import extract, write_layers

CITY = Path("asia/china/chongqing/chongqing")
OUT = Path("raw-sources/chongqing/metro")
BOUNDS = (106.41, 29.37, 106.61, 29.85)
CITY_CACHE = ROOT / "city466.parquet"
CITY_SHA = "312dc6fc5582647c8554fd75f07d9787cb3b61d2a1de1444a8ec3a5b086fd813"
DISTRICTS = ("yuzhong", "dadukou", "shapingba", "jiulongpo", "nanan", "beibei", "banan", "liangjiang")
# Relative to the published activity areas, not administrative polygon extents.
CORE_DISTANCE_M = 250
SHORE_DISTANCE_M = 300
CITY_NOTES = (
    "Overture buildings, partition 00466, local subset [106.41,29.37,106.61,29.85]. Supplementary "
    "East Asian Buildings footprints retain GERS IDs, require area >= 18 m², and are excluded where "
    "OSM overlaps at least 20% of the smaller outline. Corridor version retains all eligible OSM "
    "footprints plus supplementary centroids within 250 m of district rectangles or 300 m of "
    "Yangtze / Jialing river areas. Merged vector database under ODbL 1.0."
)


def cache(partition):
    # The STAC bbox of adjacent partition 00465 just touches the west edge:
    # its only intersecting row group (93) has maximum centroid 106.40963843 E.
    # All in-bounds centroids therefore come from the nine groups of 00466.
    if partition:
        file = pq.ParquetFile(partition)
    else:
        store = fs.S3FileSystem(anonymous=True, region="us-west-2")
        file = pq.ParquetFile(KEY, filesystem=store, pre_buffer=True)
    table = select(file.read_row_groups(GROUPS + [32]), BOUNDS)
    ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as tmp:
        path = Path(tmp) / CITY_CACHE.name
        pq.write_table(table, path, compression="zstd")
        if hashlib.sha256(path.read_bytes()).hexdigest() != CITY_SHA:
            raise ValueError("Unexpected GeoParquet subset. Verify release, partition and PyArrow version")
        path.replace(CITY_CACHE)
    write_attribution(OUT, CITY_SHA, CITY_NOTES)
    print(CITY_CACHE, len(table), CITY_SHA)


def city_key(feature):
    """Stable identity even for disconnected shells of the same OSM relation."""
    p = feature["properties"]
    return (p.get("osm_type", "overture"), p.get("osm_id") or p["id"],
            p["centroidLon"], p["centroidLat"])


def district_extents():
    return {slug: json.loads((CITY / slug / "manifest.json").read_text(encoding="utf-8"))["bounds"]
            for slug in DISTRICTS}


def corridor_mask(layers, extents, table):
    # Project to metres at the city midpoint. Keep the named main stems and
    # select real OSM river surfaces crossing them, not every catchment pond.
    origin = np.array([(BOUNDS[0]+BOUNDS[2])/2, (BOUNDS[1]+BOUNDS[3])/2])
    scale = np.array([111320*math.cos(math.radians(origin[1])), 110860])

    def project(coords):
        return (coords-origin)*scale

    stems = sh.union_all([shape(f["geometry"]) for f in layers["channel"]
                          if f["properties"]["name"] in ("长江", "嘉陵江")])
    banks = [shape(f["geometry"]) for f in layers["water"] if f["properties"].get("water") == "river"]
    banks = [bank for bank in banks if bank.intersection(stems).length > .0005]
    shore = sh.transform(sh.union_all(banks), project)
    districts = sh.transform(sh.union_all([sh.box(*b) for b in extents.values()]), project)
    zone = sh.union(shore.buffer(SHORE_DISTANCE_M), districts.buffer(CORE_DISTANCE_M))
    sh.prepare(zone)
    centers = sh.centroid(sh.from_wkb(table["geometry"].to_numpy()))
    return sh.covers(zone, sh.transform(centers, project))


def write_zip(name, layers):
    with TemporaryDirectory(dir=OUT) as tmp:
        target = Path(tmp) / (name + ".zip")
        write_layers(target, name, layers, TIMESTAMP)
        target.replace(OUT / target.name)


def build(pbf, corridor_only):
    if hashlib.sha256(pbf.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Expected the pinned Chongqing Geofabrik PBF")
    if not CITY_CACHE.exists() or hashlib.sha256(CITY_CACHE.read_bytes()).hexdigest() != CITY_SHA:
        raise ValueError("Run --cache first")
    layers, stamp = extract(pbf, BOUNDS, None, 1.5)
    if stamp != TIMESTAMP:
        raise ValueError("Unexpected PBF timestamp")
    extents = district_extents()
    osm = layers["building"]
    table = pq.read_table(CITY_CACHE)
    mask = corridor_mask(layers, extents, table)
    selected = table.take(np.flatnonzero(mask))
    OUT.mkdir(exist_ok=True, parents=True)
    corridor = list(supplement(osm, BOUNDS, 1.5, table=selected))
    print("Corridor", len(osm), "OSM +", len(corridor), "Overture", flush=True)
    write_zip("corridor", {**layers, "building": osm+corridor})
    if not corridor_only:
        full = list(supplement(osm, BOUNDS, 1.5, table=table))
        print("Full", len(osm), "OSM +", len(full), "Overture", flush=True)
        write_zip("city", {**layers, "building": osm+full})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", action="store_true")
    ap.add_argument("--partition", type=Path)
    ap.add_argument("--pbf", type=Path, default=PBF)
    ap.add_argument("--corridor-only", action="store_true")
    args = ap.parse_args()
    if args.cache:
        cache(args.partition)
    else:
        build(args.pbf, args.corridor_only)


if __name__ == "__main__":
    main()
