"""Reconstruct the geometry, district ownership and landmark registration audit.

Run from the project root with NumPy and Shapely 2. All source zips remain
unmodified. The default is read only apart from reports in raw-sources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import build_region as br
import numpy as np
import shapely as sh
from audit_building_registrations import check
from building_footprints import (
    REVIEW_PATH,
    BuildingIndex,
    same_reviewed_outline,
    typed_id,
)

BASE = Path("asia/china")
RAW = Path("raw-sources")
LOG = RAW / "china-audit"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )


def archive(region):
    name, city = region.name, region.parent.name
    if city == "shanghai":
        local = RAW / name / ("core" if name == "pudong" else "osm") / f"{name}.zip"
        return local if local.exists() else RAW / city / "metro/osm.zip"
    if city == "chongqing":
        suffix = "-merged" if name in {"banan", "dadukou", "jiulongpo"} else ""
        return RAW / name / "osm" / f"{name}{suffix}.zip"
    return RAW / city / name / "osm.zip"


def load(region):
    path = archive(region)
    with zipfile.ZipFile(path) as zf:
        layer = next(n for n in zf.namelist() if n.endswith("/building.geojson"))
        features = json.loads(zf.read(layer))["features"]
    manifest = read(region / "manifest.json")
    config = path.parent / "region-config.json"
    cfg = read(config) if config.is_file() else manifest
    if region.parent.name in ("shanghai", "chongqing"):
        cfg = {**cfg, "preserveSourceInventory": True}
    overrides = region / "building/references/style-overrides.json"
    style = read(overrides)["overrides"] if overrides.exists() else {}
    enu = br.LocalENU(manifest["origin"]["lon"], manifest["origin"]["lat"])
    return features, manifest, cfg, style, enu


def component_count(region):
    """Prove that all explicitly reviewed child traces retain the same owner."""
    path = region / "building/references/landmark-components.json"
    if not path.exists():
        return 0
    ledger = read(path)
    if ledger.get("schema") != "theworld.landmark-components/v1":
        return 0
    source = archive(region)
    if hashlib.sha256(source.read_bytes()).hexdigest() != ledger["sourceSHA256"]:
        raise ValueError(f"Source archive changed: {source}")
    rows = load(region)[0]
    features = {str(v["properties"]["osm_id"]): v for v in rows}
    owners = {e["id"]: e for e in read(region / "landmarks/registry.json")["landmarks"]}
    checked = 0
    for lm in ledger["landmarks"]:
        ident = lm["id"]
        if set(lm["replacesOsmIds"]) != set(map(str, owners[ident]["replacesOsmIds"])):
            raise ValueError(f"Ownership differs from the reviewed components for {ident}")
        children = {item["osmId"] for item in lm["componentEvidence"]}
        parents = set(lm["replacesOsmIds"]) - children
        envelope = sh.union_all([sh.geometry.shape(features[i]["geometry"]).buffer(0) for i in parents])
        for item in lm["componentEvidence"]:
            g = sh.geometry.shape(features[item["osmId"]]["geometry"]).buffer(0)
            area = g.intersection(envelope).area / g.area
            shared = g.boundary.intersection(envelope.boundary).length / g.length
            if (
                round(area, 4) != item["areaFractionInsideParent"]
                or round(shared, 4) != item["perimeterFractionShared"]
            ):
                raise ValueError(f"Changed component geometry for {ident}: {item['osmId']}")
            checked += 1
    return checked


def verify_review():
    report = read(REVIEW_PATH)
    checked = 0
    for area in report["districts"]:
        city, district = area["city"], area["district"]
        region = next(BASE.glob(f"*/{city}/{district}"))
        path = archive(region)
        if hashlib.sha256(path.read_bytes()).hexdigest() != area["sha256"]:
            raise ValueError(f"Source archive changed: {path}")
        rows = load(region)[0]
        features = {str(v["properties"]["osm_id"]): v for v in rows}
        for pair in area["pairs"]:
            a, b = pair["retained"], pair["superseded"]
            polygons = [sh.geometry.shape(features[v["sourceId"]]["geometry"]) for v in (a, b)]
            g, h = polygons
            iou = g.intersection(h).area / g.union(h).area
            aa, bb = a["baseAltM"], b["baseAltM"]
            high = min(aa + a["heightM"], bb + b["heightM"])
            ratio = (high - max(aa, bb)) / min(a["heightM"], b["heightM"])
            if (
                not same_reviewed_outline(g, h)
                or round(iou, 6) != pair["intersectionOverUnion"]
                or ratio < 0.9
                or round(ratio, 5) != pair["verticalOverlapOfShorterSpan"]
            ):
                raise ValueError(f"Unverified duplicate {b['id']}")
            checked += 1
    if checked != report["reviewedPairs"]:
        raise ValueError("Review count changed")
    print(f"Verified source hashes, geometry and recorded vertical overlap for {checked} pairs.")
    components = sum(
        component_count(p.parents[2])
        for p in BASE.glob("*/*/*/building/references/landmark-components.json")
    )
    print(f"Verified source hashes, outlines and registration of {components} reviewed components.")


def eligible(region):
    rows, m, cfg, style, enu = load(region)
    registry = region / "landmarks/registry.json"
    index = BuildingIndex(registry, rows)
    ids, circles = br.load_landmark_cutouts(registry, enu, m["bounds"], buildings=True)
    for item in br.iter_building_footprints(rows, enu, m["bounds"], index, style, cfg, ids, circles):
        props, raw, ring, cut = item[0], item[1], item[6], item[-1]
        poly = sh.Polygon(ring)
        if not poly.is_valid:
            poly = poly.buffer(0)
        yield typed_id(props, raw), poly, cut, props


def check_metro(city, ownership, areas):
    """A metro claim requires exact type / id / centroid and a real variant."""
    provenance = read(city / "metro/provenance.json")
    omitted = set()
    for item in provenance["excludedFootprints"]:
        uid = item["osm"]
        key = (uid, *item["centroid"])
        dropped = item["omittedFrom"]
        retained = item["keptIn"]
        if not {dropped, retained}.issubset(areas):
            continue
        if not {dropped, retained}.issubset(ownership.get(key, set())):
            raise ValueError(f"Invalid source ownership: {item}")
        mid = provenance["districtVariants"][dropped]["buildings"]["mid"]
        if not (city / "metro" / mid).is_file():
            raise FileNotFoundError(f"Missing metro rendering variant {mid}")
        omitted.add((key, dropped))
    for key, districts in ownership.items():
        active = [d for d in districts if (key, d) not in omitted]
        if len(active) != 1:
            raise ValueError(f"Expected one active metro owner of {key}, got {active}")
    return len(omitted)


def inspect(regions, strict=False):
    # Query raw external rings for the actual eligible extrusions. A shared edge
    # has zero area and is not considered a duplicate. Report cross-city imports
    # separately, as cities ship in separate viewers and asset packages.
    ownership = []
    polygons = []
    claimed = defaultdict(list)
    anchors = defaultdict(list)
    counts = {}
    mismatches = {}
    registry_ids = defaultdict(set)
    regions_by_city = defaultdict(list)
    metro_owners = defaultdict(lambda: defaultdict(set))
    strata = []
    for region in regions:
        city = region.parent.name
        district = region.name
        regions_by_city[region.parent].append(region)
        registry = read(region / "landmarks/registry.json")["landmarks"]
        for lm in registry:
            for oid in lm.get("replacesOsmIds", []):
                claimed[city, str(oid).split("/")[-1]].append(f"{district}/{lm['id']}")
            anchors[city, lm["lon"], lm["lat"]].append(f"{district}/{lm['id']}")
        flags = Counter()
        for uid, poly, cut, props in eligible(region):
            if poly.is_empty:
                raise ValueError(f"Empty source geometry {district} {uid}")
            flags["physicalFootprints"] += 1
            flags["explicitOrAnchorReplacements"] += int(cut)
            registry_ids[city].add(uid.split("/")[-1])
            if city in ("shanghai", "chongqing"):
                metro_owners[region.parent][uid, props["centroidLon"], props["centroidLat"]].add(district)
            strata.append(tuple(props.get(v) for v in ("layer", "min_height", "building:min_level")))
            ownership.append((city, district, uid))
            polygons.append(poly)
        key = city + "/" + district
        flags["registrations"] = len(registry)
        counts[key] = dict(flags)
        stats = read(region / "manifest.json")["stats"]
        observed = {
            "buildingsCount": flags["physicalFootprints"],
            "buildingsMidCount": flags["physicalFootprints"] - flags["explicitOrAnchorReplacements"],
            "landmarksCount": len(registry),
        }
        for field, value in observed.items():
            if stats.get(field) != value:
                mismatches.setdefault(key, {})[field] = {"expected": value, "published": stats.get(field)}
        print(key, dict(flags), flush=True)
    metro_copies = {
        k.name: check_metro(k, v, {r.name for r in regions_by_city[k]})
        for k, v in metro_owners.items()
        if len(regions_by_city[k]) == 8
    }
    registrations = [check(k.name, v) for k, v in regions_by_city.items()]
    geometries = np.array(polygons)
    a, b = sh.STRtree(geometries).query(geometries, predicate="intersects")
    select = a < b
    a, b = a[select], b[select]
    area = sh.area(geometries)
    intersection = sh.area(sh.intersection(geometries[a], geometries[b]))
    iou = intersection / (area[a] + area[b] - intersection)
    issue = Counter()
    examples = []
    for k in np.flatnonzero(iou >= 0.80):
        city, slug, uid = ownership[a[k]]
        city2, slug2, uid2 = ownership[b[k]]
        if city != city2:
            category = "separate-city-archives"
        elif slug != slug2:
            category = (
                "shared-metro-owner"
                if city in metro_copies and uid == uid2
                else "shared-district-footprint"
            )
        elif uid == uid2:
            category = "same-source-id"
        else:
            category = "review-by-hand"
        issue[category] += 1
        examples.append(
            {
                "category": category,
                "a": ownership[a[k]],
                "b": ownership[b[k]],
                "iou": round(float(iou[k]), 6),
                "ownersA": claimed.get((city, uid.split("/")[-1]), []),
                "ownersB": claimed.get((city2, uid2.split("/")[-1]), []),
                "differentVerticalTags": strata[a[k]] != strata[b[k]],
            }
        )
    same = [
        {"city": k[0], "lon": k[1], "lat": k[2], "landmarks": v} for k, v in anchors.items() if len(v) > 1
    ]
    unowned = [
        {"city": city, "id": k, "landmarks": v}
        for (city, k), v in claimed.items()
        if k not in registry_ids[city]
    ]
    shared = [{"city": city, "id": k, "landmarks": v} for (city, k), v in claimed.items() if len(v) > 1]
    failures = sum(reg["confirmedDuplicates"] for reg in registrations)
    out = {
        "counts": counts,
        "manifestMismatches": mismatches,
        "verifiedMetroOmissions": metro_copies,
        "confirmedRegistrationDuplicates": failures,
        "eligible": len(polygons),
        "sameCityDuplicateAnchors": same,
        "multipleRegistrationsPerId": shared,
        "unmatchedReplacementIds": unowned,
        "overlapCounts": dict(issue),
        "intersections": examples,
    }
    save(LOG / "footprint-audit.json", out)
    print(
        "Eligible",
        len(polygons),
        "shared anchors",
        len(same),
        "multiple claims",
        len(shared),
        "id not in current extent",
        len(unowned),
        "overlap candidates",
        dict(issue),
    )
    print(
        "Confirmed duplicates",
        failures,
        "validated metro omissions",
        metro_copies,
        "districts with inconsistent counts",
        len(mismatches),
    )
    if strict and failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", action="append", help="restrict to this city slug")
    parser.add_argument("--district", action="append", help="restrict to this district slug")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on confirmed repeated assets or reviewed duplicate tower shafts.",
    )
    parser.add_argument(
        "--verify-review",
        action="store_true",
        help="Verify source archives and the reviewed shaft ledger only.",
    )
    opts = parser.parse_args()
    if opts.verify_review:
        verify_review()
        raise SystemExit(0)
    areas = [
        p.parents[1]
        for p in sorted(BASE.glob("*/*/*/landmarks/registry.json"))
        if (not opts.city or p.parents[2].name in opts.city)
        and (not opts.district or p.parents[1].name in opts.district)
    ]
    if not areas:
        parser.error("No matching districts")
    inspect(areas, opts.strict)
