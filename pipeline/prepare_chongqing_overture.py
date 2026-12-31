#!/usr/bin/env python3
"""Supplement fresh Geofabrik OSM with Overture's East Asian Buildings footprints.

Requires pyarrow 27, shapely 2.2 and osmium 4.4.
  python3 pipeline/prepare_chongqing_overture.py --cache
  python3 pipeline/prepare_chongqing_overture.py --bounds 106.535 29.481 106.551 29.4938
  python3 pipeline/prepare_chongqing_overture.py --bounds 106.535 29.481 106.551 29.4938 \
    --channel 长江 --out raw-sources/jiulongpo/osm/jiulongpo.zip

Pass --partition /path/to/cached-part-00466.parquet with --cache after the
release rotates out of S3, or keep the exact subset.parquet for offline use.

© OpenStreetMap contributors, Overture Maps Foundation. ODbL 1.0.
https://docs.overturemaps.org/attribution/
Qian Shi et al., East Asian Buildings, Zenodo, doi:10.5281/zenodo.8174931,
CC BY 4.0. Modifications: spatial selection, size filtering, OSM deduplication
and optional topology-preserving simplification. This source supplies no heights.
"""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow.fs as fs
import pyarrow.parquet as pq
import shapely as sh
from shapely.geometry import shape

from prepare_chongqing_osm import CACHE, PBF, SHA256, TIMESTAMP
from prepare_pudong_osm import extract, feature, write_layers

ROOT = Path("raw-sources/chongqing/overture")
SUBSET = ROOT / "subset.parquet"
SUBSET_SHA256 = "fb9edd4e3fb4de612dde147323c8f7bb99113a5a457fa1fb6fd875ddd17806a1"
RELEASE = "2026-12-16.0"
STAC = f"https://stac.overturemaps.org/{RELEASE}/buildings/building/00466/00466.json"
KEY = (f"overturemaps-us-west-2/release/{RELEASE}/theme=buildings/type=building/"
       "part-00466-dcfa97da-7253-54c4-ab62-dc78dd8d8704-c000.zstd.parquet")
GROUPS = [2, 3, 8, 9, 10, 11, 12, 14]
COVERAGE = (106.426, 29.369, 106.612, 29.599)
DATASET = "doi:10.5281/zenodo.8174931"
SUBSET_NOTES = (
    "Overture buildings, partition 00466, local subset [106.426,29.369,106.612,29.599]. "
    "Only East Asian Buildings added to Geofabrik OSM. Supplementary outlines retain GERS IDs. "
    "Prefer OSM where footprints substantially overlap. The merged vector database remains under ODbL 1.0."
)


def write_attribution(folder, sha256, notes):
    """Write the upstream credits consumed by district and city builders."""
    entries = [
        {
            "name": "© OpenStreetMap contributors, Overture Maps Foundation",
            "license": "ODbL-1.0",
            "url": "https://docs.overturemaps.org/attribution/",
            "licenseUrl": "https://opendatacommons.org/licenses/odbl/1-0/",
            "source": STAC,
            "release": RELEASE,
            "subsetSHA256": sha256,
            "notes": notes,
        },
        {
            "name": ("Qian Shi et al., A First High-quality Vector Data of Buildings in East Asian Countries "
                     "Based on a Comprehensive Large-scale Mapping Framework, Zenodo (2023)"),
            "license": "CC-BY-4.0",
            "url": "https://doi.org/10.5281/zenodo.8174931",
            "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
            "source": DATASET,
            "version": "2024-11-01",
            "notes": ("Derived footprint outlines via Overture. Spatial selection, size filter (18 m²), "
                      "deduplication against OSM and topology-preserving simplification. "
                      "These outlines do not supply measured building heights."),
        },
    ]
    folder.mkdir(exist_ok=True, parents=True)
    text = json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
    (folder / "attribution.json").write_text(text, encoding="utf-8")


def select(table, bounds):
    geom = sh.from_wkb(table["geometry"].to_numpy())
    points = sh.centroid(geom)
    x, y = sh.get_x(points), sh.get_y(points)
    w, s, e, n = bounds
    return table.take(np.flatnonzero((x >= w) & (x <= e) & (y >= s) & (y <= n)))


def cache(partition=None):
    # All STAC partitions intersecting COVERAGE reduce to 00466. Its footer
    # min/max bounds identify eight row groups, avoiding a full 485 MB download.
    if partition:
        reader = pq.ParquetFile(partition)
    else:
        s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
        reader = pq.ParquetFile(KEY, filesystem=s3, pre_buffer=True)
    if reader.metadata.num_rows != 4850792:
        raise ValueError(f"Wrong partition. See {STAC}")
    subset = select(reader.read_row_groups(GROUPS), COVERAGE)
    if len(subset) != 151300:
        raise ValueError("Unexpected row count for pinned release")
    ROOT.mkdir(parents=True, exist_ok=True)
    # Avoid replacing a shared cache with an incomplete download or a different
    # serialization. The recorded district digests use PyArrow 27.0.0.
    with TemporaryDirectory(dir=ROOT) as tmp:
        candidate = Path(tmp) / SUBSET.name
        pq.write_table(subset, candidate, compression="zstd")
        if hashlib.sha256(candidate.read_bytes()).hexdigest() != SUBSET_SHA256:
            raise ValueError("Unexpected subset digest. Verify release, partition and PyArrow version")
        candidate.replace(SUBSET)
    write_attribution(ROOT, SUBSET_SHA256, SUBSET_NOTES)
    print(SUBSET, len(subset), SUBSET_SHA256)


def supplement(osm, bounds, simplify_m, *, table=None):
    if table is None:
        table = select(pq.read_table(SUBSET), bounds)
    # The Overture copy of OSM is a month older than Geofabrik's, so only
    # add the explicitly attributed East Asian vector footprints. Preserve
    # the original GERS UUID separately from numeric OSM identifiers.
    tree = sh.STRtree([shape(f["geometry"]) for f in osm])
    for batch in table.to_batches(max_chunksize=4096):
        yield from supplement_batch(tree, batch, simplify_m)


def supplement_batch(tree, batch, simplify_m):
    for row in batch.to_pylist():
        sources = row["sources"]
        if sources[0]["dataset"] == "OpenStreetMap" or row["is_underground"]:
            continue
        if any(s["dataset"] != DATASET or s["license"] != "CC-BY-4.0" for s in sources):
            raise ValueError(f"Unexpected source: {sources}")
        for poly in sh.get_parts(sh.from_wkb(row["geometry"])):
            center = poly.centroid
            area = poly.area * 111320 * 110860 * np.cos(np.radians(center.y))
            if area < 18:
                continue
            hits = tree.geometries.take(tree.query(poly, predicate="intersects"))
            # Prefer the newer OSM survey where one source segments a larger
            # building into multiple outlines. Mere edge contact is harmless.
            if len(hits) and np.any(sh.area(sh.intersection(hits, poly)) >=
                                    .2 * np.minimum(sh.area(hits), poly.area)):
                continue
            attrs = {"id": row["id"], "building": "yes", "sources": sources,
                     "overtureRelease": RELEASE, "overtureVersion": row["version"],
                     "centroidLon": round(center.x, 7), "centroidLat": round(center.y, 7)}
            for field, tag in (("height", "height"), ("num_floors", "building:levels")):
                if row[field] is not None:
                    attrs[tag] = row[field]
            outline = poly.simplify(simplify_m / 111000) if simplify_m else poly
            yield feature(outline, attrs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", action="store_true", help="Build local cache of the pinned Overture release")
    parser.add_argument("--partition", type=Path, help="Local copy of Overture partition 00466")
    parser.add_argument("--bounds", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    parser.add_argument("--pbf", type=Path, default=PBF)
    parser.add_argument("--channel", action="append", help="Named river to include, repeatable")
    parser.add_argument("--simplify-m", type=float, default=1.5)
    parser.add_argument("--out", type=Path, help="Write full merged ZIP. Without this, estimate counts from cache")
    args = parser.parse_args()
    if args.cache:
        cache(args.partition)
        return
    if not args.bounds or args.simplify_m < 0:
        parser.error("--bounds is required. Simplification must be non-negative")
    w, s, e, n = args.bounds
    if not (w < e and s < n and sh.box(*COVERAGE).covers(sh.box(*args.bounds))):
        parser.error(f"Expected W S E N within {COVERAGE}")
    if not SUBSET.exists() or hashlib.sha256(SUBSET.read_bytes()).hexdigest() != SUBSET_SHA256:
        parser.error("Run --cache to produce the pinned Chongqing GeoParquet subset")
    if args.out:
        if hashlib.sha256(args.pbf.read_bytes()).hexdigest() != SHA256:
            parser.error("Expected the pinned Chongqing OSM snapshot")
        layers, stamp = extract(args.pbf, args.bounds, args.channel, args.simplify_m)
        osm = layers["building"]
    else:
        with zipfile.ZipFile(CACHE) as z:
            raw = json.loads(z.read("central/building.geojson"))
        if raw["timestamp"] != TIMESTAMP:
            parser.error("Rebuild the central OSM lookup with prepare_chongqing_osm.py --cache")
        osm = [f for f in raw["features"] if w <= f["properties"]["centroidLon"] <= e
               and s <= f["properties"]["centroidLat"] <= n]
    additional = list(supplement(osm, args.bounds, args.simplify_m))
    print(f"OSM {len(osm)} + Overture {len(additional)} = {len(osm)+len(additional)} footprints")
    if args.out:
        osm.extend(additional)
        write_layers(args.out, args.out.stem, layers, stamp)


if __name__ == "__main__":
    main()
