"""Select complete SF extension footprints from the archived, audited metro extract.

Prepare the metro input with prepare_san_francisco_osm.py --fetch --metro.
Then run from the repository root:
    python pipeline/prepare_san_francisco_extensions.py
    python pipeline/prepare_san_francisco_extensions.py --tall-parts
No GLBs or shared catalog updates.
"""
import argparse
import json
import math
import zipfile
from collections import Counter

import osmium
import shapely as sh
from shapely.geometry import shape

from prepare_san_francisco_osm import (
    ART, BASE, METRO, PBF, PBF_SHA, PILOTS, TIMESTAMP, dump, feature, inside, sha, write_layers,
)

BLOCKS = {
    "salesforce-transbay": (-122.3995, 37.785, -122.392, 37.792),
    "transamerica": (-122.4055, 37.792, -122.3995, 37.7963),
    "lombard-street": (-122.41975, 37.8012, -122.418, 37.8032),
    "montgomery-market": (-122.4055, 37.7875, -122.3995, 37.792),
    "yerba-buena": (-122.4065, 37.7807, -122.3995, 37.7875),
    "rincon-hill": (-122.392, 37.785, -122.389, 37.791),
    "union-square": (-122.4119, 37.7844, -122.4065, 37.79),
    "market-van-ness": (-122.4202, 37.773, -122.4164, 37.778),
    "russian-hill": (-122.4137, 37.798, -122.4124, 37.7994),
}
SOURCE = BASE / "metro/osm"
SOURCE_SHA = "d28bd83d996136e8eac8001e87fe49c5314129a6dd27325379355b601bf7bdb2"


def prepare(slug, bounds, tables, heights, metadata, piers):
    clip = sh.box(*bounds)
    sh.prepare(clip)
    out = BASE / slug / "osm"
    out.mkdir(parents=True, exist_ok=True)
    layers = {layer: [] for layer in tables}
    origins, refs = Counter(), {}
    records = []
    for f in tables["building"]:
        t = f["properties"]
        x, y = t["centroidLon"], t["centroidLat"]
        if not inside(x, y, bounds):
            continue
        layers["building"].append(f)
        u = t["uid"]
        kind, suffix = u.split("/", 1)
        origins[kind if kind in ("gers", "datasf") else "osm"] += 1
        poly = shape(f["geometry"])
        area = poly.area * 88000 * 111000
        tags = {k: v for k, v in t.items() if k not in ("uid", "osm_id", "osm_type", "id", "centroidLon", "centroidLat")}
        flags = ["Small footprint retained"] if area < 18 else []
        if not t.get("height") and suffix in heights:
            refs[suffix] = heights[suffix]
            if refs[suffix]["heightM"] < 2:
                flags.append("Low height estimate. Verify before assigning landmark credit.")
        records.append(dict(uid=u, centroid=[x, y], approximateAreaM2=round(area, 2),
                            geometrySha256=sha(sh.to_wkb(poly, byte_order=1)), tags=tags, review=flags))
    for layer in ("road", "water", "channel"):
        for f in tables[layer]:
            g = shape(f["geometry"])
            if not clip.intersects(g):
                continue
            for piece in sh.get_parts(g.intersection(clip)):
                if piece.geom_type == ("Polygon" if layer == "water" else "LineString") and not piece.is_empty:
                    layers[layer].append(feature(piece, f["properties"]))
    deck = [f for f in piers if clip.intersects(shape(f["geometry"]))]
    dump(out / "piers.geojson", dict(type="FeatureCollection", features=deck))
    path = out / f"{slug}.zip"
    write_layers(path, slug, layers, TIMESTAMP)
    dump(out / "height-overrides.json", {"overrides": refs})
    info = dict(slug=slug, bounds=bounds, sourceArchive=str(path), sha256=sha(path.read_bytes()),
                counts={k: len(v) for k, v in layers.items()}, origins=dict(origins),
                command=f"python pipeline/prepare_san_francisco_extensions.py --slug {slug}",
                parentArchive=metadata["sourceArchive"], parentSha256=SOURCE_SHA,
                parentCommand="python pipeline/prepare_san_francisco_osm.py --fetch --metro",
                environment=metadata["environment"], retention=metadata["retention"],
                selection=metadata["selection"] + [
                    "Exact subset of the frozen metro archive. No municipal additions outside the four initial pilots.",
                    "Use the same full polygons, stable IDs and centroid coordinates as the parent. Clip vector lines and water only."],
                supplementalHeights=dict(count=len(refs), sha256=sha((out / "height-overrides.json").read_bytes()),
                                         method="Retain the parent height reference where no explicit OSM height is present."),
                sources=metadata["sources"][:2])
    dump(out / "attribution.json", info)
    info.update(minimumDistinctLandmarks=math.ceil(len(records)/20),
                distinctSourceObjects=len({r["uid"] for r in records}),
                geometryHash="SHA-256 of WGS84 WKB, little endian, before mesh cleaning",
                candidates=records)
    dump(out / "inventory.json", info)
    print(slug, origins, info["sha256"], flush=True)


def tall_parts(tables):
    """Recreate the per-block tall lists, source parts and metro height corrections.

    A part is attached if at least half its area is inside the parent footprint.
    Full parent/part geometry stays in the source cache. Tower membership, references,
    shared podiums and height decisions are pinned in the lightweight city inventory.
    """
    audit = json.loads((ART / "tall-building-inventory.json").read_bytes())
    if sha(PBF.read_bytes()) != PBF_SHA or audit["metroSha256"] != SOURCE_SHA:
        raise ValueError("Source version differs from the reviewed inventory")
    ids = [r.get("towerPartId", r["sourceIds"][0]) for r in audit["buildings"]]
    if len(set(ids)) != len(ids) or len(ids) != audit["count"]:
        raise ValueError("Duplicate or missing physical tower")
    districts = {}
    for d in audit["districts"]:
        slug = d["slug"]
        path = BASE / slug / "osm" / f"{slug}.zip"
        if sha(path.read_bytes()) != d["sourceSha256"]:
            raise ValueError(f"{slug} archive differs from the inventory")
        districts[slug] = dict(slug=slug, bounds=d["bounds"], count=d["footprintCount"],
                               minimum=d["minimumDistinctLandmarks"], tallCount=d["tallBuildings"],
                               sha256=d["sourceSha256"], buildings=[])
    owner = {r["sourceIds"][0]: r["district"] for r in audit["buildings"]}
    main = {f["properties"]["uid"]: f for f in tables["building"] if f["properties"]["uid"] in owner}
    parents = list(main)
    polygons = [shape(main[u]["geometry"]) for u in parents]
    tree = sh.STRtree(polygons)
    features = {slug: [] for slug in districts}
    factory = osmium.geom.WKBFactory()
    areas = (osmium.FileProcessor(PBF).with_areas()
             .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
             .with_filter(osmium.filter.KeyFilter("building:part")))
    for obj in areas:
        if obj.tags.get("building:part") == "no":
            continue
        geom = sh.make_valid(sh.from_wkb(factory.create_multipolygon(obj)))
        if geom.area <= 1e-16:
            continue
        uid = ("way/" if obj.from_way() else "relation/") + str(obj.orig_id())
        for i in tree.query(geom, predicate="intersects"):
            overlap = geom.intersection(polygons[i]).area / geom.area
            if overlap < 0.5:
                continue
            parent = parents[i]
            props = dict(parentUid=parent, uid=uid, insideFraction=round(overlap, 6), **dict(obj.tags))
            features[owner[parent]].append(feature(geom, props))
    for r in audit["buildings"]:
        slug = r["district"]
        uid = r["sourceIds"][0]
        props = main[uid]["properties"]
        district = districts[slug]
        if not inside(props["centroidLon"], props["centroidLat"], district["bounds"]):
            raise ValueError(f"{uid} is outside its owner {slug}")
        row = dict(name=r["name"], rank=r["rank"], heightM=r["heightM"], uid=uid,
                   ref=r["referencePoint"], parts=r["osmPartIds"], sourceIds=r["sourceIds"],
                   osmHeight=props.get("height"), levels=props.get("building:levels"),
                   osmUrl="https://www.openstreetmap.org/" + uid, index=audit["sources"]["index"],
                   references=[r["heightUrl"]])
        if "ownerUrl" in r:
            row["references"].append(r["ownerUrl"])
        if "towerPartId" in r:
            if not any(f["properties"]["uid"] == r["towerPartId"] and f["properties"]["parentUid"] == uid
                       for f in features[slug]):
                raise ValueError(f"Missing tower part for {r['name']}")
            row.update(sharedPodium=True, physicalTowerPart=r["towerPartId"])
        if "initialLandmarkId" in r:
            row["existingLandmarkId"] = r["initialLandmarkId"]
        row["referenceFloors"] = r["referenceFloors"]
        district["buildings"].append(row)
    credit = ("© OpenStreetMap contributors, ODbL-1.0, BBBike 2026-12-26T00:00:00Z. "
              "building:part polygons >=50% by area inside one selected source building. "
              "Raw, no height correction.")
    for slug, d in districts.items():
        if len(d["buildings"]) != d["tallCount"]:
            raise ValueError(f"Incorrect tower count for {slug}")
        out = BASE / slug / "osm"
        dump(out / "tall.json", d)
        parts = dict(type="FeatureCollection", source=credit, features=features[slug])
        (out / "building-parts.geojson").write_text(json.dumps(parts), encoding="utf-8")
        print(f"{slug}: {d['tallCount']} towers, {len(features[slug])} mapped building parts")
    overrides = {}
    for r in audit["reviewedExceptions"]:
        if "correctedHeightM" in r:
            key = r["correctionAppliesTo"].split("/")[-1]
            overrides[key] = dict(heightM=r["correctedHeightM"], heightSource=r["heightSource"],
                                  sourceIds=r["sourceIds"], source=r.get("source") or r["lidarSource"])
    dump(SOURCE / "reviewed-height-overrides.json", {"overrides": overrides})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", action="append", choices=sorted(BLOCKS))
    parser.add_argument("--tall-parts", action="store_true", help="Reconstruct tower source inputs for every audited block")
    args = parser.parse_args()
    zones = dict(PILOTS)
    for slug, bounds in BLOCKS.items():
        clip = sh.box(*bounds)
        if not sh.box(*METRO).covers(clip) or any(clip.intersection(sh.box(*b)).area for b in zones.values()):
            raise ValueError(f"Invalid or overlapping ownership for {slug}")
        zones[slug] = bounds
    path = SOURCE / "metro.zip"
    if sha(path.read_bytes()) != SOURCE_SHA:
        raise ValueError("Restore pinned metro archive before extending the city")
    with zipfile.ZipFile(path) as z:
        tables = {name: json.loads(z.read(f"metro/{name}.geojson"))["features"]
                  for name in ("building", "road", "water", "channel")}
    if args.tall_parts:
        tall_parts(tables)
        return
    heights = {k: v for name in ("height-overrides", "supplemental-heights")
               for k, v in json.loads((SOURCE / f"{name}.json").read_bytes())["overrides"].items()}
    metadata = json.loads((SOURCE / "attribution.json").read_bytes())
    piers = json.loads((SOURCE / "piers.geojson").read_bytes())["features"]
    for slug in args.slug or BLOCKS:
        prepare(slug, BLOCKS[slug], tables, heights, metadata, piers)


if __name__ == "__main__":
    main()
