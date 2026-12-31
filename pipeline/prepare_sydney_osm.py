#!/usr/bin/env python3
"""Prepare Sydney inner-harbour source ZIPs. No mesh generation.

Run python pipeline/prepare_sydney_osm.py --cache to fill missing pinned inputs,
or omit --cache to work offline. Requires osmium, pyarrow, numpy and shapely >= 2.
Use minimumBuildingAreaM2 = 0.1 in build_region.py so small buildings survive.
"""
import argparse
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import osmium
import pyarrow.parquet as pq
import shapely as sh

from prepare_pudong_osm import ROADS, TAGS, feature, write_layers
from prepare_san_francisco_osm import deconflict, dump, fetch_bytes, inside, properties, row, sha

BASE = Path("raw-sources/sydney")
CACHE = BASE / "planning"
BOUNDS = {
    "metro": (151.185, -33.886, 151.233, -33.834),
    "circular-quay-east": (151.21065, -33.8641, 151.2194, -33.8527),
    "the-rocks-waterfront": (151.2075, -33.8616, 151.21065, -33.8519),
    "martin-place": (151.2062, -33.8686, 151.213, -33.8664),
    "town-hall": (151.2049, -33.8742, 151.208, -33.8704),
    "barangaroo-south": (151.199, -33.8679, 151.20335, -33.8603),
    "darling-harbour": (151.1975, -33.8763, 151.2036, -33.8679),
    "milsons-point": (151.206, -33.8519, 151.213, -33.84595),
    "kirribilli-point": (151.2166, -33.8527, 151.2204, -33.8502),
}
# Additional non-overlapping windows for the 100 m tower audit.
# A separate option preserves all pilot inventories and archive hashes.
EXTENSIONS = {
    "north-sydney-cbd": (151.2055, -33.8407, 151.2103, -33.8366),
    "millers-point-grosvenor": (151.20335, -33.8647, 151.2075, -33.8607),
    "circular-quay-west-bridge-street": (151.2075, -33.8647, 151.21065, -33.8616),
    "west-wynyard": (151.20335, -33.8679, 151.2062, -33.8647),
    "australia-square-wynyard": (151.2062, -33.8664, 151.21065, -33.8647),
    "east-bridge-chifley": (151.21065, -33.8664, 151.2132, -33.8641),
    "king-street-north": (151.2062, -33.8704, 151.2132, -33.8686),
    "sussex-kent-towers": (151.2036, -33.8742, 151.2049, -33.8704),
    "pitt-street-sydney-tower": (151.208, -33.8742, 151.2132, -33.8704),
    "bathurst-street": (151.2049, -33.8763, 151.2092, -33.8742),
    "world-square-liverpool": (151.2036, -33.8795, 151.2092, -33.8763),
    "hyde-park-south": (151.2092, -33.8792, 151.213, -33.8742),
    "darling-square-haymarket": (151.2006, -33.8822, 151.2036, -33.8763),
    "capitol-sydney-central": (151.2036, -33.8822, 151.2092, -33.8795),
    "central-park-uts": (151.1998, -33.8858, 151.2022, -33.8828),
    "central-station-atlassian": (151.2036, -33.8847, 151.2075, -33.8822),
    "darlinghurst-west": (151.2164, -33.8745, 151.2173, -33.8736),
    "darlinghurst-horizon": (151.2187, -33.8766, 151.2198, -33.8753),
    "kings-cross-elan": (151.2225, -33.8767, 151.2236, -33.8755),
}
PBF = CACHE / "syd.osm.pbf"
PBF_URL = "https://download.bbbike.org/osm/bbbike/Sydney/Sydney.osm.pbf"
TIMESTAMP = "2026-12-26T00:00:00Z"
PBF_SHA = "6dc8a346d7ebb1f5eab496e04d07ea35f0c1f16f2bac6d9f40cd1815765e5f24"
RELEASE = "2026-12-16.0"
ROOT = f"https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/release/{RELEASE}/theme=buildings/type=building/"
# STAC building items intersecting the metro envelope. End byte offsets exclusive.
# Cache just the id-through-geometry column chunks of matching groups and the metadata.
PARTS = {
    "00329": ("1ce55617-67a4-5a90-bf86-8822c8ecec6f", 695143548,
              "d14bad4b57941b762edb39ba3fb4d1102e4fbca27466271ae40bc8645e99e0ce", [
        (127, 326873150, 328971933, "61bfd74bf342434270120e6acdf4013470a9032220e54b7c3b6862f4e63579bf")]),
    "00331": ("938ee063-4c47-585d-8f9f-f33d307552f0", 609412046,
              "f2a2dcb3c6f19adc52cd34a5bfd722f5972a7ec47dce97388cf31be8c408c850", [
        (32, 79113697, 81444933, "d8ca7242a9dd149dc1c026f542737a0224186e10426edce4e17f823f4ed02d0c"),
        (34, 83888087, 86422296, "a3021bc188b81ca51ba69f4589da344877b315d42d1e54c0ca74e95d1f6cf136")]),
}
HARBOUR = ("relation/1252425", "relation/15522136", "relation/1249186")
PYLONS = {156584774, 156584778, 156584782, 156584787, 156584791, 156584795,
          156584800, 156584805, 156584811, 156584815, 382401361}
# Reviewed nested components that carry a second building=* tag. Only one
# footprint per coherent building. Retain the original shapes and separate heights.
PARENTS = {
    **{k: 51065527 for k in range(408117948, 408117954)},  # Circular Quay Station
    547758503: 387782064,  # InterContinental
    1577336301: 104948253, 1577336299: 104948253,  # Sydney Town Hall
    409035208: 558597093,  # Novotel Darling Harbour
    1383490218: 1192861895, 1383490219: 1192861895,  # two elevated shelters on one base
    # Nested storefronts and building parts in the wider connector. Do not merge
    # separate residential/office towers merely because they share a podium.
    670425472: 220544646, 256771846: 605424989, 256771870: 605424989,
    256771945: 605424989, 256773091: 605424990, 256773150: 605424992,
    256773200: 605424992, 256773246: 605424992, 256780842: 605425007,
    335700574: 605425007, 409035066: 548822752, 514947295: 556356845,
    514947291: 514947290, 737433590: 703244081, 737434874: 703244081,
    **{k: 537521148 for k in (843472683, 843472684, 843472686, 843472687,
                              843472688, 843472689, 843472690)},
    # Near-identical rings of the same structure (library, townhouse, RSL).
    1574913691: 258090592, 423229172: 587377279, 624652148: 1362988888,
}
FIELDS = TAGS | {"addr:housenumber", "addr:street", "building:use", "building:part",
                 "start_date", "historic", "source:height", "level", "description",
                 "location", "building:min_level", "min_height", "route", "bridge:support"}


def read_overture(download):
    records, digests = [], []
    for index, (asset, size, footer, groups) in PARTS.items():
        url = ROOT + f"part-{index}-{asset}-c000.zstd.parquet"
        path = CACHE / f"{index}.parquet"
        ranges = [(None, size - 2097152, size, footer), *groups]
        if download and not path.exists():
            tmp = path.with_suffix(".partial")
            with tmp.open("wb") as stream:
                stream.write(b"PAR1")
                for _, start, stop, digest in ranges:
                    raw = fetch_bytes(url, start, stop)
                    if sha(raw) != digest:
                        raise ValueError(f"Overture {url} changed at byte {start}")
                    stream.seek(start)
                    stream.write(raw)
            tmp.replace(path)
        with path.open("rb") as stream:
            for ix, start, stop, digest in ranges:
                stream.seek(start)
                if sha(stream.read(stop - start)) != digest:
                    raise ValueError(f"Bad cached bytes for {url} at {start}")
                digests.append(dict(url=url, rowGroup=ix, byteRangeInclusive=[start, stop-1], sha256=digest))
        columns = ["id", "geometry", "names", "height", "sources", "class", "subtype",
                   "num_floors", "is_underground"]
        with pq.ParquetFile(path) as pf:
            table = pf.read_row_groups([g[0] for g in groups], columns=columns)
        centroids = sh.centroid(sh.from_wkb(table["geometry"].to_numpy()))
        selected = np.flatnonzero(sh.contains(sh.box(*BOUNDS["metro"]), centroids))
        for t in table.take(selected).to_pylist():
            # Reject unexpected licences and postpone source reconciliation to the metro pass.
            if any(s["license"] != "ODbL-1.0" for s in t["sources"]):
                raise ValueError(t["sources"])
            records.append(row("gers/" + t.pop("id"), sh.from_wkb(t.pop("geometry")), t))
    return records, dict(name=f"Overture Maps Foundation {RELEASE} / Microsoft ML Buildings",
                         license="ODbL-1.0", url="https://docs.overturemaps.org/attribution/",
                         upstream="https://github.com/microsoft/GlobalMLBuildingFootprints", ranges=digests)


def exclusion(uid, t):
    value = t.get("building")
    if not value:
        return "building:part only"
    if value in ("no", "underground", "roof", "ship"):
        return "building=" + value
    if t.get("location") == "underground" or all(z.startswith("-") for z in t.get("level", "").split(";")):
        return "entirely below ground"
    if uid.startswith("way/"):
        num = int(uid[4:])
        if num in PYLONS or num == 826091625:
            return "bridge component"
        if num in PARENTS:
            return "component of way/" + str(PARENTS[num])
    return None


def read_osm(download):
    if download and not PBF.exists():
        data = fetch_bytes(PBF_URL, 0, 59040903)
        if sha(data) != PBF_SHA:
            raise ValueError(f"BBBike rotated. Restore {TIMESTAMP} Sydney snapshot with SHA-256 {PBF_SHA}")
        PBF.write_bytes(data)
    if sha(PBF.read_bytes()) != PBF_SHA:
        raise ValueError(f"Incorrect BBBike bytes. Restore SHA-256 {PBF_SHA}")
    objects = (osmium.FileProcessor(PBF).with_areas()
               .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA | osmium.osm.WAY))
               .with_filter(osmium.filter.KeyFilter("building", "building:part", "natural",
                                                    "man_made", "route", "highway")))
    if objects.header.get("osmosis_replication_timestamp") != TIMESTAMP:
        raise ValueError("Unexpected PBF header")
    factory = osmium.geom.WKBFactory()
    clip = sh.box(*BOUNDS["metro"])
    sh.prepare(clip)
    footprints, excluded = {}, []
    vectors = {k: [] for k in ("harbour", "piers", "inland", "route", "road")}
    for obj in objects:
        t = obj.tags
        if obj.is_way():
            if t.get("route") == "ferry":
                kind = "route"
            elif (t.get("highway") in ROADS and t.get("tunnel", "no") == "no"
                  and not t.get("layer", "0").startswith("-") and t.get("location") != "underground"
                  and t.get("area") != "yes"):
                kind = "road"
            else:
                continue
            geom = sh.from_wkb(factory.create_linestring(obj))
            uid = f"way/{obj.id}"
        else:
            if not obj.num_rings()[0]:
                continue
            geom = sh.from_wkb(factory.create_multipolygon(obj))
            if not clip.intersects(geom):
                continue
            uid = ("way/" if obj.from_way() else "relation/") + str(obj.orig_id())
            if t.get("building") or t.get("building:part"):
                reason = exclusion(uid, t)
                for p in geom.geoms:
                    if not clip.contains(p.centroid):
                        continue
                    record = row(uid, p, {k: v for k, v in t if k in FIELDS})
                    if reason:
                        excluded.append((record, reason))
                        continue
                    key = p.exterior.normalize().wkb
                    if key in footprints:
                        old = footprints[key]
                        if old[0].startswith("relation/"):
                            excluded.append((record, "same exterior as " + old[0]))
                            continue
                        excluded.append((old, "same exterior as " + uid))
                    footprints[key] = record
            if uid in HARBOUR:
                kind = "harbour"
            elif t.get("man_made") == "pier":
                kind = "piers"
            elif t.get("natural") == "water":
                kind = "inland"
            else:
                continue
        if clip.intersects(geom):
            vectors[kind].append((geom.intersection(clip), uid, dict(t)))
    records = list(footprints.values())
    lookup = {r[0]: r for r in records}
    for (key, p, _, _, fields), reason in excluded:
        if not reason.startswith("component of "):
            continue
        parent = lookup[reason.removeprefix("component of ")]
        if p.intersection(parent[1]).area / p.area < .95:
            raise ValueError(f"Check reviewed component {key}")
        parent[4].setdefault("sourceComponents", []).append(key)
        if key in {"way/409035208", "way/1574913691"} and fields.get("name"):
            parent[4].setdefault("name", fields["name"])
    return records, vectors, excluded


def build(slug, bounds, vectors, water, records, ov, excluded, sources):
    out = BASE / "metro" if slug == "metro" else BASE / slug / "osm"
    out.mkdir(parents=True, exist_ok=True)
    target = out / ("osm.zip" if slug == "metro" else f"{slug}.zip")
    clip = sh.box(*bounds)
    sh.prepare(clip)
    layers = {k: [] for k in ("building", "road", "water", "channel")}
    wet = water.intersection(clip)
    for p in sh.get_parts(wet):
        if p.geom_type == "Polygon" and p.area > 0:
            layers["water"].append(feature(p, dict(natural="water", name="Port Jackson",
                                                   sourceRelations=HARBOUR)))
    for kind, layer in (("road", "road"), ("route", "channel")):
        for g, key, t in vectors[kind]:
            if not clip.intersects(g):
                continue
            shape = g.intersection(wet if kind == "route" else clip)
            for piece in sh.get_parts(shape):
                if piece.geom_type == "LineString" and piece.length > 0:
                    layers[layer].append(feature(piece, properties(key, {k:v for k,v in t.items() if k in FIELDS})))
    origins, inventory, overrides = Counter(), [], {}
    for uid, poly, x, y, tags in records:
        if not inside(x, y, bounds):
            continue
        source = "gers" if uid.startswith("gers/") else "osm"
        origins[source] += 1
        props = properties(uid, tags)
        props.update(centroidLon=x, centroidLat=y)
        # OSM layer is relative overlap ordering, not a negative floor number.
        # Keep the original tag in the audit and expose above-ground levels to
        # the compiler's underground filters. Some station entrance buildings
        # lack heights: use generic massing for these, retaining their use.
        if str(props.get("layer", "")).startswith("-"):
            props["sourceLayer"] = props.pop("layer")
        if str(props.get("level", "")).startswith("-"):
            props["sourceLevel"] = props["level"]
            props["level"] = ";".join(i for i in props["level"].split(";") if not i.startswith("-"))
        if props.get("building") == "train_station" and not (props.get("height") or props.get("building:levels")):
            props["building:use"] = props["building"]
            props["building"] = "yes"
        if source == "gers":
            if tags.get("names"):
                props["name"] = tags["names"]["primary"]
            if tags.get("height") and tags["height"] > 0:
                overrides[uid.split("/")[1]] = dict(heightM=tags["height"],
                    heightSource=f"Overture Maps {RELEASE} / Microsoft ML Buildings")
        layers["building"].append(feature(poly, props))
        area = poly.area * 92500 * 110920
        flags = []
        if area < 18:
            flags.append("Small footprint retained")
        if source == "gers":
            flags.append("Machine-detected footprint. Check ground photos before considering as a landmark.")
        if tags.get("tourism") == "attraction":
            flags.append("Check for rides and other structures. No landmark credit without a distinct building.")
        inventory.append(dict(uid=uid, centroid=[x,y], approximateAreaM2=round(area,2),
                              geometrySha256=sha(poly.wkb), tags=tags, review=flags))
    reviewed = [feature(g, dict(properties(key, t), reason=reason, geometrySha256=sha(g.wkb)))
                for (key, g, x, y, t), reason in excluded if inside(x, y, bounds)]
    aux = {"excluded": reviewed}
    for kind in ("inland", "piers", "harbour", "route"):
        aux[kind] = [dict(feature(g, t), id=uid) for g, uid, t in vectors[kind] if clip.intersects(g)]
    sidecars = {}
    for key, items in aux.items():
        path = out / (key + ".geojson")
        path.write_text(json.dumps(dict(type="FeatureCollection", features=items), ensure_ascii=False))
        sidecars[key] = dict(file=str(path), count=len(items), sha256=sha(path.read_bytes()))
    write_layers(target, slug, layers, TIMESTAMP)
    info = dict(slug=slug, bounds=bounds, sourceArchive=str(target), sha256=sha(target.read_bytes()),
                counts={k:len(v) for k,v in layers.items()}, origins=dict(origins),
                rawOverture=sum(inside(r[2], r[3], bounds) for r in ov), minimumBuildingAreaM2=0.1,
                minimumDistinctLandmarks=math.ceil(len(inventory)/20) if slug != "metro" else None,
                excluded=dict(Counter(f["properties"]["reason"] for f in reviewed)),
                command="python pipeline/prepare_sydney_osm.py" + (" --extensions" if slug in EXTENSIONS else ""),
                sources=sources, ancillary=sidecars)
    dump(out / "attribution.json", info)
    dump(out / "height-overrides.json", {"overrides": overrides})
    dump(out / "inventory.json", dict(info, candidates=inventory))
    return info


def verify(extensions=False):
    """Check archive bytes, valid geometries, ownership, and small-footprint compatibility."""
    from build_region import LocalENU, _clean_ring, _ring_signed_area_xz, triangulate_polygon_xz
    summary = json.loads((CACHE / "counts.json").read_text())
    all_bounds = dict(BOUNDS)
    if extensions:
        all_bounds.update(EXTENSIONS)
        summary.update(json.loads((CACHE / "counts-extensions.json").read_text()))
    owners, metro = set(), set()
    for slug, bounds in all_bounds.items():
        item = summary[slug]
        path = Path(item["sourceArchive"])
        enu = LocalENU((bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2)
        if sha(path.read_bytes()) != item["sha256"]:
            raise ValueError(f"Digest mismatch in {slug}")
        with zipfile.ZipFile(path) as archive:
            layers = {k: json.loads(archive.read(f"{slug}/{k}.geojson"))["features"]
                      for k in ("building", "water", "road", "channel")}
        if {k: len(v) for k, v in layers.items()} != item["counts"]:
            raise ValueError(f"Layer counts changed in {slug}")
        water = sh.union_all([sh.geometry.shape(f["geometry"]) for f in layers["water"]])
        if any(sh.geometry.shape(f["geometry"]).difference(water).length > 1e-8 for f in layers["channel"]):
            raise ValueError(f"Ferry outside water in {slug}")
        keys = set()
        for f in layers["building"]:
            t, g = f["properties"], f["geometry"]
            key = (t["uid"], t["centroidLon"], t["centroidLat"], sha(sh.geometry.shape(g).wkb))
            if key in keys or not inside(key[1], key[2], bounds) or not sh.geometry.shape(g).is_valid:
                raise ValueError(f"Invalid or duplicate footprint {key}")
            pts = _clean_ring(g["coordinates"][0], enu, min_dist=.1)
            if len(pts) < 3 or abs(_ring_signed_area_xz(pts)) < .1 or not triangulate_polygon_xz(pts):
                raise ValueError(f"Degenerate ring {key}")
            keys.add(key)
        if slug == "metro":
            metro = keys
        else:
            if not keys <= metro or keys & owners or item["minimumDistinctLandmarks"] != math.ceil(len(keys)/20):
                raise ValueError(f"Membership or 5% gate mismatch in {slug}")
            owners.update(keys)
    print(f"Verified {len(owners)} uniquely assigned focus footprints in {len(metro)} metro footprints")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", action="store_true", help="download missing snapshot byte ranges")
    parser.add_argument("--verify", action="store_true", help="verify existing ZIPs without rebuilding")
    parser.add_argument("--extensions", action="store_true",
                        help="Prepare 19 additional tower blocks, or verify them together with the pilot set")
    args = parser.parse_args()
    if args.extensions:
        zones = {k: sh.box(*v) for k,v in BOUNDS.items() if k != "metro"}
        for slug, bounds in EXTENSIONS.items():
            rect = sh.box(*bounds)
            if (slug in zones or not sh.box(*BOUNDS["metro"]).covers(rect)
                    or any(zone.intersection(rect).area > 0 for zone in zones.values())):
                raise ValueError(f"Inconsistent assigned bounds in {slug}")
            zones[slug] = rect
    if args.verify:
        verify(args.extensions)
        return
    CACHE.mkdir(exist_ok=True, parents=True)
    names = EXTENSIONS if args.extensions else BOUNDS
    suffix = "-extensions" if args.extensions else ""
    dump(CACHE / f"bounds{suffix}.json", names)
    records, vectors, excluded = read_osm(args.cache)
    ov, source = read_overture(args.cache)
    # Newer primary OSM replaces the entire older OSM branch of Overture.
    supplements = [q for q in ov if q[4]["sources"][0]["dataset"] == "Microsoft ML Buildings"]
    if any(q[4]["is_underground"] for q in supplements):
        raise ValueError("Review changed vertical classifications in Overture")
    added, overlaps = deconflict(records, supplements)
    if overlaps:
        raise ValueError(f"Review changed cross-source overlaps: {overlaps}")
    if {key for _, key, _ in vectors["harbour"]} != set(HARBOUR):
        raise ValueError("Missing Port Jackson source polygons")
    water = sh.union_all([g for g, _, _ in vectors["harbour"]])
    for x, y, expected in [(151.211,-33.853,True), (151.20,-33.87,True),
                           (151.208,-33.872,False), (151.2151,-33.8571,False)]:
        if water.contains(sh.Point(x, y)) != expected:
            raise ValueError(f"Check shoreline at {x},{y}")
    sources = [dict(name="© OpenStreetMap contributors via BBBike Sydney", license="ODbL-1.0",
                    url=PBF_URL, attribution="https://www.openstreetmap.org/copyright",
                    timestamp=TIMESTAMP, sha256=PBF_SHA), source]
    summary = {}
    for slug, bounds in names.items():
        info = build(slug, bounds, vectors, water, records + added, ov, excluded, sources)
        summary[slug] = {k: info[k] for k in ("bounds", "sourceArchive", "sha256", "counts",
                                           "origins", "minimumDistinctLandmarks")}
    dump(CACHE / f"counts{suffix}.json", summary)
    print("Sydney", {k: v["counts"]["building"] for k, v in summary.items()})
    print("Minimum distinct landmarks", sum(v["minimumDistinctLandmarks"] or 0 for v in summary.values()))


if __name__ == "__main__":
    main()
