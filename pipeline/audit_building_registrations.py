"""Audit physical landmark ownership using only published city assets and stdlib.

python pipeline/audit_building_registrations.py --strict
python pipeline/audit_building_registrations.py --strict --city hangzhou --out report.json

For the separate source-polygon scan use audit_china_footprints.py. A repeated
anchor, an overlapping bounding circle or a shared podium ID alone is not proof.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from building_footprints import REVIEWED


def footprint_claims(entry):
    return {str(v).split("/")[-1] for v in entry.get("replacesOsmIds", [])}


def vertical_overlap(a, b):
    """Shared fraction of the shorter nominal above-ground span."""
    if any(v.get("heightM") is None or v.get("baseAltM") is None for v in (a, b)):
        return None
    y = float(a["baseAltM"])
    z = float(b["baseAltM"])
    h = float(a["heightM"]) * float(a.get("scale", 1))
    k = float(b["heightM"]) * float(b.get("scale", 1))
    return max(0, min(y + h, z + k) - max(y, z)) / min(h, k) if min(h, k) > 0 else None


def classify(a, b, *, reviewed=False, same_asset=False):
    gap = 111320 * math.hypot((a["lon"] - b["lon"]) * math.cos(math.radians(a["lat"])), a["lat"] - b["lat"])
    overlap = vertical_overlap(a, b)
    part = (a.get("towerPartId"), b.get("towerPartId"))
    distinct_parts = bool(part[0] and part[1] and part[0] != part[1])
    coincident = (
        gap < 0.01
        and abs(a.get("yawDeg", 0) - b.get("yawDeg", 0)) < 1e-6
        and abs(a.get("scale", 1) - b.get("scale", 1)) < 1e-8
    )
    duplicate = bool(
        (overlap or 0) >= 0.90
        and not distinct_parts
        and ((reviewed and gap < 4.05) or (coincident and same_asset))
    )
    if duplicate:
        why = "reviewed duplicate tower trace" if reviewed else "identical asset and placement"
    elif distinct_parts:
        why = "distinct tower parts"
    elif overlap == 0:
        why = "disjoint vertical spans"
    elif footprint_claims(a) & footprint_claims(b):
        why = "shared source or podium"
    else:
        why = "nearby anchor without sufficient evidence"
    return {
        "distanceM": round(gap, 4),
        "overlap": round(overlap, 5) if overlap is not None else None,
        "confirmed": duplicate,
        "reason": why,
    }


def check(city, regions):
    records = []
    claims = defaultdict(set)
    positions = defaultdict(set)
    known = set()
    same_site = set()
    for region in regions:
        by_id = defaultdict(set)
        registry = json.loads((region / "landmarks/registry.json").read_text(encoding="utf-8"))
        for lm in registry["landmarks"]:
            k = len(records)
            records.append((region, lm))
            for uid in footprint_claims(lm):
                claims[uid].add(k)
                by_id[uid].add(k)
            # Check neighbouring cells, too. A displacement below one cm can
            # straddle a rounded coordinate boundary.
            x, y = math.floor(lm["lon"] * 1e6), math.floor(lm["lat"] * 1e6)
            for i in (x - 1, x, x + 1):
                for j in (y - 1, y, y + 1):
                    for earlier in positions.get((i, j), ()):
                        same_site.add((earlier, k))
            positions[x, y].add(k)
        for first, second in REVIEWED.get((city, region.name), ()):
            for a in by_id[str(first)]:
                for b in by_id[str(second)]:
                    if a != b:
                        known.add(tuple(sorted((a, b))))
    for group in claims.values():
        if len(group) > 1:
            same_site.update(combinations(sorted(group), 2))
    flags = []
    for x, y in sorted(known | same_site):
        ar, a = records[x]
        br, b = records[y]
        identical = False
        if abs(a["lon"] - b["lon"]) < 1e-6 and abs(a["lat"] - b["lat"]) < 1e-6:
            identical = (
                hashlib.sha256((ar / a["file"]).read_bytes()).digest()
                == hashlib.sha256((br / b["file"]).read_bytes()).digest()
            )
        flags.append(
            dict(
                a=f"{ar.name}/{a['id']}",
                b=f"{br.name}/{b['id']}",
                **classify(a, b, reviewed=(x, y) in known, same_asset=identical),
            )
        )
    return {
        "city": city,
        "regions": len(regions),
        "landmarks": len(records),
        "confirmedDuplicates": sum(v["confirmed"] for v in flags),
        "pairs": flags,
    }


def audit(root, cities):
    result = []
    for path in sorted(root.glob("*/*")):
        if cities and path.name not in cities:
            continue
        areas = sorted(p.parents[1] for p in path.glob("*/landmarks/registry.json"))
        if areas:
            result.append(check(path.name, areas))
    if not result or (cities and set(cities) != {c["city"] for c in result}):
        raise ValueError("No registrations found for requested city or cities")
    return {
        "schema": "theworld.registration-audit/v1",
        "cities": result,
        "regions": sum(c["regions"] for c in result),
        "landmarks": sum(c["landmarks"] for c in result),
        "confirmedDuplicates": sum(c["confirmedDuplicates"] for c in result),
        "otherPairs": sum(len(c["pairs"]) - c["confirmedDuplicates"] for c in result),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("asia/china"))
    parser.add_argument("--city", action="append")
    parser.add_argument("--out", type=Path, default=Path("raw-sources/china-audit/registrations.json"))
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on a confirmed duplicate.")
    opts = parser.parse_args()
    summary = audit(opts.root, opts.city)
    opts.out.parent.mkdir(parents=True, exist_ok=True)
    opts.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"{len(summary['cities'])} cities, {summary['regions']} districts, {summary['landmarks']} "
        f"registrations, {summary['confirmedDuplicates']} confirmed duplicates, "
        f"{summary['otherPairs']} other candidate pair(s). Report: {opts.out}"
    )
    if opts.strict and summary["confirmedDuplicates"]:
        raise SystemExit(1)
