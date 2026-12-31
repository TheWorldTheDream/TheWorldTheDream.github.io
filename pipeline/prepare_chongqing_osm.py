#!/usr/bin/env python3
"""Extract Chongqing streets, buildings and river polygons. Search local OSM names.

© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright
Dependencies: osmium 4.4 and shapely 2.2. Download the pinned Geofabrik file
to raw-sources/chongqing/osm/chongqing.osm.pbf, or pass its location via --pbf.

  python3 pipeline/prepare_chongqing_osm.py --cache
  python3 pipeline/prepare_chongqing_osm.py --search '洪崖洞|来福士' --footprint
  python3 pipeline/prepare_chongqing_osm.py --layer place --search '四川美术|慈云寺'
  python3 pipeline/prepare_chongqing_osm.py --layer bridge --search '千厮门'
  python3 pipeline/prepare_chongqing_osm.py --bounds 106.574 29.56 106.59 29.572
  python3 pipeline/prepare_chongqing_osm.py --bounds 106.574 29.56 106.59 29.572 \
      --channel 长江 --channel 嘉陵江 --out raw-sources/yuzhong/osm/yuzhong.zip

The search cache covers the central urban area, not administrative boundaries.
Extraction always reads the full snapshot, so edge buildings keep their outlines.
The place index includes named points and area centres for context only. These
are not additional building footprints and are never used to create geometry.
"""

import argparse
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

import osmium
import shapely as sh
from shapely.geometry import shape

from prepare_pudong_osm import extract, write_layers

RAW = Path("raw-sources/chongqing/osm")
PBF = RAW / "chongqing.osm.pbf"
SOURCE = "https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf"
SHA256 = "8012be8e31196de1d11da5da7b683a288507549630c1144654b6ae8d5130cb30"
TIMESTAMP = "2026-12-30T21:21:26Z"
CENTRAL = (106.18, 29.16, 106.94, 29.99)
CACHE = RAW / "central.zip"
PLACES = RAW / "places.jsonl"


def index_places(pbf):
    """Retain name-only locations, e.g. campus outlines and museum POI nodes."""
    objects = (osmium.FileProcessor(pbf).with_areas()
               .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE | osmium.osm.AREA))
               .with_filter(osmium.filter.KeyFilter("name", "name:zh", "name:en")))
    factory = osmium.geom.WKBFactory()
    w, s, e, n = CENTRAL
    keys = ("amenity", "tourism", "historic", "leisure", "office", "landuse",
            "railway", "public_transport", "shop", "man_made", "building", "place")
    count = 0
    with PLACES.open("w", encoding="utf-8") as out:
        for obj in objects:
            if obj.is_node():
                x, y = obj.location.lon, obj.location.lat
                osm_id = f"node/{obj.id}"
            elif obj.num_rings()[0]:
                geom = sh.from_wkb(factory.create_multipolygon(obj))
                if geom.is_empty:
                    continue
                x, y = geom.centroid.coords[0]
                osm_id = ("way/" if obj.from_way() else "relation/") + str(obj.orig_id())
            else:
                continue
            if not (w <= x <= e and s <= y <= n):
                continue
            tags = obj.tags
            names = dict.fromkeys(tags.get(k) for k in ("name", "name:zh", "name:en"))
            entry = {"id": osm_id, "name": " / ".join(filter(None, names)),
                     "lon": round(x, 7), "lat": round(y, 7)}
            entry.update((k, tags[k]) for k in keys if k in tags)
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
            count += 1
    print(f"{PLACES}: {count} points / area centres")


def search_places(bounds, pattern):
    w, s, e, n = bounds or CENTRAL
    count = 0
    with PLACES.open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if not (w <= record["lon"] <= e and s <= record["lat"] <= n):
                continue
            count += 1
            if pattern and pattern.search(record["id"] + " " + record["name"]):
                print(line.rstrip())
    print(f"place: {count} in bounds")


def inspect_features(archive, layer, bounds, pattern, footprint):
    source = "road" if layer == "bridge" else layer
    path = next(n for n in archive.namelist() if n.endswith(f"/{source}.geojson"))
    clip = sh.box(*bounds) if bounds else None
    count = 0
    for feat in json.loads(archive.read(path))["features"]:
        tags = feat["properties"]
        if layer == "bridge" and tags.get("bridge", "no") == "no" and tags.get("layer", "0") == "0":
            continue
        if layer == "building" and bounds:
            w, s, e, n = bounds
            if not (w <= tags["centroidLon"] <= e and s <= tags["centroidLat"] <= n):
                continue
        if layer != "building" and clip and not clip.intersects(shape(feat["geometry"])):
            continue
        count += 1
        if pattern is None or not pattern.search(json.dumps(tags, ensure_ascii=False)):
            continue
        geom = shape(feat["geometry"])
        print(geom.bounds, json.dumps(tags, ensure_ascii=False))
        if footprint and layer == "building":
            x, y = geom.centroid.coords[0]
            dx = 111320 * math.cos(math.radians(y))
            print("XZ", [(round((lon-x)*dx, 1), round((y-lat)*110860, 1))
                         for lon, lat in geom.exterior.coords])
    print(f"{layer}: {count} in bounds")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cache", action="store_true", help="Build unsimplified central ZIP and name index")
    mode.add_argument("--out", type=Path, help="Extract district ZIP from PBF")
    mode.add_argument("--zip", type=Path, help="Inspect an existing district ZIP instead of central.zip")
    parser.add_argument("--pbf", type=Path, default=PBF)
    parser.add_argument("--bounds", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    parser.add_argument("--channel", action="append", help="River name, repeatable. Default: all named channels")
    parser.add_argument("--simplify-m", type=float, default=1.5, help="Use 0 to keep all building vertices")
    parser.add_argument("--layer", choices=("building", "water", "channel", "road", "bridge", "place"),
                        default="building")
    parser.add_argument("--search", help="Regex matching names, tags or OSM/GERS IDs. Omit for counts")
    parser.add_argument("--footprint", action="store_true", help="Local metre X,Z outlines of matching buildings")
    args = parser.parse_args()
    if args.bounds and not (args.bounds[0] < args.bounds[2] and args.bounds[1] < args.bounds[3]):
        parser.error("Expected west < east and south < north")
    if args.out or args.cache:
        if args.out and (not args.bounds or args.simplify_m < 0):
            parser.error("--out needs --bounds and a non-negative simplification tolerance")
        if args.cache and (args.bounds or args.channel):
            parser.error("--cache uses fixed bounds and all channels. Use --out for a district")
        if not args.pbf.is_file() or hashlib.sha256(args.pbf.read_bytes()).hexdigest() != SHA256:
            parser.error(f"Expected a complete {SOURCE} at {args.pbf}, SHA-256 {SHA256}")
        target = CACHE if args.cache else args.out
        # The common extractor assembles multipolygons before clipping, omits
        # tunnels and negative layers and retains bridge, layer, lanes and oneway.
        layers, stamp = extract(args.pbf, args.bounds or CENTRAL, args.channel,
                                0 if args.cache else args.simplify_m)
        if stamp != TIMESTAMP:
            parser.error(f"Unexpected replication timestamp: {stamp}")
        write_layers(target, target.stem, layers, stamp)
        if args.cache:
            index_places(args.pbf)
        return
    if args.channel:
        parser.error("--channel filters extracted centerlines. For search use --layer channel --search NAME")
    if args.layer == "place" and args.zip:
        parser.error("--layer place uses the central name index. Use --bounds for a local search")
    if not args.zip and args.bounds and not sh.box(*CENTRAL).covers(sh.box(*args.bounds)):
        parser.error("Bounds outside central cache. Extract using --out and then inspect using --zip")
    path = PLACES if args.layer == "place" else args.zip or CACHE
    if not path.is_file():
        parser.error(f"Missing {path}. Build the lookup files with --cache")
    pattern = re.compile(args.search, re.I) if args.search else None
    if args.layer == "place":
        search_places(args.bounds, pattern)
        return
    with zipfile.ZipFile(path) as archive:
        inspect_features(archive, args.layer, args.bounds, pattern, args.footprint)


if __name__ == "__main__":
    main()
