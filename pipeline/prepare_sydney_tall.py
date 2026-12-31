#!/usr/bin/env python3
"""Recover Sydney modelling task sheets and full OSM component rings.

First run prepare_sydney_osm.py and prepare_sydney_osm.py --extensions.
The reviewed city inventory pins parent IDs, vertical status, parts and URLs.
No remote queries or building geometry changes are made here.
"""

import argparse
import hashlib
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

import shapely as sh

CITY = Path("oceania/australia/new-south-wales/sydney")
BASE = Path("raw-sources/sydney")
METRO = BASE / "metro"
CREDIT = ("© OpenStreetMap contributors, ODbL 1.0, via BBBike Sydney, 2026-12-26T00:00:00Z. "
          "Component rings from the frozen exclusion layer. Parent and part associations "
          "come from the reviewed Sydney inventory. Heights are original OSM tags.")


def checked_bytes(path, expected):
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch in {path}")
    return content


def key(feature):
    # A multipolygon may contain disjoint buildings with the same relation ID.
    p = feature["properties"]
    return p["uid"], p["centroidLon"], p["centroidLat"]


def footprints(source, slug, expected):
    checked_bytes(source, expected)
    with zipfile.ZipFile(source) as archive:
        rows = json.loads(archive.read(f"{slug}/building.geojson"))["features"]
    result = {key(f): f for f in rows}
    if len(rows) != len(result):
        raise ValueError(f"Duplicate footprint IDs in {source}")
    return result


def save(path, data, verify):
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    if verify:
        if path.read_bytes() != payload:
            raise ValueError(f"Stale source sheet: {path}")
    else:
        path.write_bytes(payload)


def check_buildings(audit):
    buildings = audit["buildings"]
    parents = Counter(x["sourceIds"][0] for x in buildings)
    status = Counter(x["status"] for x in buildings)
    ranks = {r["rank"] for r in buildings}
    if (len(ranks) != len(buildings) or len(buildings) != audit["count"]
            or len(parents) != audit["distinctParentFootprints"]
            or status != {"completed": audit["completedCount"], "topped-out": audit["toppedOutCount"]}):
        raise ValueError("Invalid tower identity, parent or status totals")
    assigned = set()
    for row in buildings:
        uid = row["sourceIds"][0]
        rank = row["rank"]
        if parents[uid] > 1 and row.get("sharedPodium") != uid:
            raise ValueError(f"Ambiguous complex at {uid}")
        if row.get("towerPartId") and row["towerPartId"] not in row["osmPartIds"]:
            raise ValueError(f"Incorrect physical tower part at {rank}")
        if row["heightM"] < audit["thresholdM"] or not row["heightUrl"]:
            raise ValueError(f"Missing source for rank {rank}")
        if row["status"] == "topped-out" and not row.get("statusEvidence"):
            raise ValueError(f"Missing construction milestone for rank {rank}")
        for pid in row["osmPartIds"]:
            if pid in assigned:
                raise ValueError(f"Repeated component: {pid}")
            assigned.add(pid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare existing sheets without rewriting them.")
    args = parser.parse_args()
    audit = json.loads((CITY / "tall-building-inventory.json").read_bytes())
    check_buildings(audit)
    metro = footprints(METRO / "osm.zip", "metro", audit["metroSha256"])
    excluded = json.loads(checked_bytes(METRO / "excluded.geojson", audit["metroComponentSha256"]))
    components = {f["properties"]["uid"]: f for f in excluded["features"]}
    # The observation turret is a separate structure. Supply the rooftop rings
    # to the district that owns the retail building, outside the tower count.
    structure = next(x for x in audit["reviewedExceptions"] if x["name"] == "Sydney Tower Eye")
    seen, ranks = set(), set()
    for district in audit["districts"]:
        slug = district["slug"]
        root = BASE / slug / "osm"
        bounds = district["bounds"]
        selected = footprints(root / f"{slug}.zip", slug, district["sourceSha256"])
        if seen.intersection(selected) or len(selected) != district["footprintCount"]:
            raise ValueError(f"Repeated or missing footprint in {slug}")
        seen.update(selected)
        for uid, f in selected.items():
            p = f["properties"]
            if (metro.get(uid) != f or not bounds[0] <= p["centroidLon"] < bounds[2]
                    or not bounds[1] <= p["centroidLat"] < bounds[3]):
                raise ValueError(f"Footprint mismatch for {slug}: {uid}")
        by_uid = {f["properties"]["uid"]: f for f in selected.values()}
        records = [r for r in audit["buildings"] if r["district"] == slug]
        minimum = math.ceil(len(selected) / 20)
        if len(records) != district["tallBuildings"] or minimum != district["minimumDistinctLandmarks"]:
            raise ValueError(f"Source tally differs for {slug}")
        sheet = dict(slug=slug, bounds=bounds, count=len(selected), minimum=minimum,
                     tallCount=len(records), sha256=district["sourceSha256"], buildings=[])
        features = []
        links = [(r["sourceIds"][0], pid, r["rank"]) for r in records for pid in r["osmPartIds"]]
        if structure["parentUid"] in by_uid:
            links.extend((structure["parentUid"], pid, None) for pid in structure["sourceIds"])
        for uid, pid, rank in links:
            f = components[pid]
            parent = sh.make_valid(sh.geometry.shape(by_uid[uid]["geometry"]))
            part = sh.make_valid(sh.geometry.shape(f["geometry"]))
            overlap = parent.intersection(part).area / part.area
            # The complete Westpac Place building:part outline extends east
            # beyond the only building=* feature. The inventory retains all
            # five linked components explicitly rather than inventing an ID.
            if overlap < 0.5 and uid != "way/544300934":
                raise ValueError(f"Check parent for {pid} at {uid}")
            props = dict(f["properties"], parentUid=uid, insideFraction=round(overlap, 6),
                         tallBuildingRank=rank)
            features.append(dict(f, properties=props))
        for record in records:
            ranks.add(record["rank"])
            uid = record["sourceIds"][0]
            p = by_uid[uid]["properties"]
            row = dict(record, uid=uid, ref=record["referencePoint"], parts=record["osmPartIds"],
                       osmHeight=p.get("height"), levels=p.get("building:levels"),
                       parent=[p["centroidLon"], p["centroidLat"]],
                       osmUrl="https://www.openstreetmap.org/" + uid, index=audit["sources"]["index"],
                       references=[record["heightUrl"], *record.get("additionalSources", [])])
            if "towerPartId" in record:
                row["physicalTowerPart"] = record["towerPartId"]
            sheet["buildings"].append(row)
        save(root / "building-parts.geojson", dict(type="FeatureCollection", source=CREDIT, features=features), args.verify)
        save(root / "tall.json", sheet, args.verify)
        print(f"{slug}: {len(selected)} footprints, {len(records)} towers, {len(features)} component rings")
    if len(ranks) != audit["count"]:
        raise ValueError("Missing district assignments")
    print(f"{len(seen)} unique district footprints, {len(ranks)} unique tower tasks")


if __name__ == "__main__":
    main()
