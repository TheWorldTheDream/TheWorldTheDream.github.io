#!/usr/bin/env python3
"""Prepare and inspect Shanghai district OSM layers (osmium 4.4, shapely 2.2).

Use the Geofabrik snapshot and default source shown in prepare_pudong_osm.py.
© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright

Example extraction and footprint inspection:
  python3 pipeline/prepare_shanghai_osm.py --bounds 121.482 31.229 121.495 31.246 \
      --channel 黄浦江 --out raw-sources/huangpu/osm/huangpu.zip
  python3 pipeline/prepare_shanghai_osm.py --zip raw-sources/huangpu/osm/huangpu.zip \
      --search '海关|银行' --footprint
"""

import argparse
import json
import math
import re
import zipfile
from pathlib import Path

import shapely as sh
from shapely.geometry import shape

from prepare_pudong_osm import RAW, extract, write_layers


def inspect_layer(archive, layer, bounds, pattern, footprint):
    path = next(n for n in archive.namelist() if n.endswith(f"/{layer}.geojson"))
    features = json.loads(archive.read(path))["features"]
    clip = sh.box(*bounds) if bounds else None
    count = 0
    for feature in features:
        attrs = feature["properties"]
        if layer == "building" and bounds:
            x, y = attrs["centroidLon"], attrs["centroidLat"]
            if not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]):
                continue
        if clip and layer != "building" and not clip.intersects(shape(feature["geometry"])):
            continue
        count += 1
        if pattern is None:
            continue
        name = attrs.get("name", "")
        ids = attrs.get("osm_id", attrs.get("osmWayIds"))
        if not pattern.search(f"{name} {attrs.get('name:en', '')} {ids}"):
            continue
        geom = shape(feature["geometry"])
        x, y = geom.centroid.coords[0]
        print(f"{ids} {name} ({x:.7f}, {y:.7f}) {geom.bounds} "
              f"height={attrs.get('height', '-')} levels={attrs.get('building:levels', '-')}")
        if footprint and layer == "building":
            # Metres relative to the unprojected footprint centroid, +Z south.
            dx = 111320 * math.cos(math.radians(y))
            print("XZ", [(round((lon - x) * dx, 1), round((y - lat) * 110860, 1))
                         for lon, lat in geom.exterior.coords])
    print(f"{layer}: {count} in bounds")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pbf", type=Path, default=RAW / "shanghai.osm.pbf")
    parser.add_argument("--bounds", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    parser.add_argument("--channel", action="append", help="River name, repeatable. Default: all named channels.")
    parser.add_argument("--simplify-m", type=float, default=1.5, help="Set to zero for original footprint vertices")
    parser.add_argument("--out", type=Path, help="Output district ZIP")
    parser.add_argument("--zip", type=Path, help="Inspect an existing archive instead of reading PBF")
    parser.add_argument("--search", help="Regular expression matching Chinese / English names or OSM IDs")
    parser.add_argument("--layer", choices=("building", "water", "channel", "road"), default="building")
    parser.add_argument("--footprint", action="store_true", help="Show building outline X,Z pairs in metres")
    args = parser.parse_args()
    if args.bounds and not (args.bounds[0] < args.bounds[2] and args.bounds[1] < args.bounds[3]):
        parser.error("Expected west < east and south < north")
    if args.zip:
        if args.out:
            parser.error("--zip only inspects existing data, omit --out")
        pattern = re.compile(args.search, re.I) if args.search else None
        with zipfile.ZipFile(args.zip) as archive:
            inspect_layer(archive, args.layer, args.bounds, pattern, args.footprint)
        return
    if not args.bounds or not args.out or args.simplify_m < 0:
        parser.error("Extraction requires --bounds, --out and non-negative simplification tolerance")
    layers, timestamp = extract(args.pbf, args.bounds, args.channel, args.simplify_m)
    write_layers(args.out, args.out.stem, layers, timestamp)


if __name__ == "__main__":
    main()
