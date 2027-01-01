"""Conservative footprint ownership for regional and city builds.

Geometry identity ignores only winding, cyclic start and a repeated closing
point. Alias lists describe inspected duplicate representations in the frozen
China extracts. An overlap alone never deletes an adjoining building.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

# (canonical tower, second copy of the same shaft). The second copy is usually
# a shaft split out of its shopping podium by _reconcile_buildings_and_parts.
# The audit verifies both source polygons and the centroids before migration.
REVIEW_PATH = Path(__file__).with_name("china_footprint_review.json")
REVIEWED = {
    (region["city"], region["district"]): [
        (int(v["retained"]["sourceId"]), int(v["superseded"]["sourceId"])) for v in region["pairs"]
    ]
    for region in json.loads(REVIEW_PATH.read_text(encoding="utf-8"))["districts"]
}


# Same exterior, confirmed provenance independent of the hero migration.
# Both commercial towers already share one registered hero. Tianhe has one
# named university building and an identical unnamed duplicate.
SAME_ENVELOPE = {
    ("guangzhou", "tianhe"): (360055897, 362682627),
    ("shenzhen", "nanshan"): (707365790, 925221226),
    ("hong-kong", "wan-chai"): (27087018, 1064828772),
}


# Two border footprints survive bounds and eligibility filtering on both sides.
# The first belongs to a registered Xiaoshan landmark. The second is part of the
# Dahua Hotel group whose remaining footprints are present in Xihu only.
BORDER_OWNER = {
    ("hangzhou", "binjiang"): {1322429255: ("xiaoshan", 120.216975, 30.180343)},
    ("hangzhou", "shangcheng"): {109882474: ("xihu", 120.156581, 30.252529)},
}


def canonical_ring(coords):
    pts = tuple((float(p[0]), float(p[1])) for p in coords)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if not pts:
        return pts
    first = min(pts)
    return min(t[i:] + t[:i] for t in (pts, pts[::-1]) for i, p in enumerate(t) if p == first)


def polygon_key(rings):
    return (canonical_ring(rings[0]), tuple(sorted(canonical_ring(h) for h in rings[1:])))


def typed_id(props, raw_id):
    raw = str(raw_id)
    kind = props.get("osm_type")
    return f"{kind}/{raw}" if kind and "/" not in raw else raw


def inside(x, z, points):
    """Even-odd containment. Sharing a single vertex is never a match."""
    a, b = points[-1]
    result = False
    for c, d in points:
        if (b > z) != (d > z) and x < (a - c) * (z - d) / (b - d) + c:
            result = not result
        a, b = c, d
    return result


def ring_centre(ring):
    """Shoelace centroid in the local metric plane."""
    u = v = total = 0.0
    a, b = ring[-1]
    for c, d in ring:
        t = a * d - b * c
        total += t
        u += (a + c) * t
        v += (b + d) * t
        a, b = c, d
    return (u / (3 * total), v / (3 * total)) if abs(total) > 1e-9 else ring[0]


def select_physical_towers(reconciled, city):
    """Filter verified duplicate traces only when the original tower still exists.

    Run before district partition/selection to avoid spending a slot on a duplicate.
    Re-check the geometry in case the PBF has been refreshed since the review.
    """
    pairs = [pair for (name, _), rows in REVIEWED.items() if city == name for pair in rows]
    if not pairs:
        return reconciled
    relevant = {str(n) for p in pairs for n in p}
    indices = defaultdict(list)
    for i, (shape, props) in enumerate(reconciled):
        key = str(props["osm_id"])
        if key in relevant:
            indices[key].append(i)
    skip = set()
    for keep, drop in pairs:
        for j in indices[str(drop)]:
            b = reconciled[j][0]
            for i in indices[str(keep)]:
                a = reconciled[i][0]
                if same_reviewed_outline(a, b):
                    skip.add(j)
                    break
    return [row for i, row in enumerate(reconciled) if i not in skip]


def same_reviewed_outline(a, b):
    if not a.is_valid or not b.is_valid or a.is_empty or b.is_empty:
        return False
    x, y = a.centroid, b.centroid
    distance = 111320 * math.hypot((x.x - y.x) * math.cos(math.radians(x.y)), x.y - y.y)
    if distance > 4.0:
        return False
    intersection = a.intersection(b).area
    return intersection >= 0.85 * (a.area + b.area - intersection)


def reviewed_aliases(city, district, rows):
    """Return exact keys instead of blacklisting an ID across detached parts."""
    pairs = REVIEWED.get((city, district), ())
    if not pairs:
        return {}
    from shapely import geometry

    relevant = {str(n) for pair in pairs for n in pair}
    shapes = defaultdict(list)
    for row in rows:
        props = row.get("properties") or {}
        uid = str(props.get("osm_id", ""))
        if uid in relevant and row.get("geometry", {}).get("type") == "Polygon":
            p = row["geometry"]
            shapes[uid].append((geometry.shape(p), polygon_key(p["coordinates"])))
    aliases = {}
    for keep, drop in pairs:
        for b, key in shapes[str(drop)]:
            if any(same_reviewed_outline(a, b) for a, _ in shapes[str(keep)]):
                aliases[str(drop), key] = str(keep)
    return aliases


def member_aliases(rows):
    """Resolve both-way-and-relation exports with identical exterior vertices.

    Require the same vertical tags. Single-shell relations retain courtyards,
    while multipolygons with separate member IDs are handled per building.
    """
    relations = defaultdict(list)
    aliases = {}
    keys = (
        "min_height",
        "height",
        "building:min_level",
        "building:levels",
        "layer",
        "level",
        "building:part",
    )

    def key(props, polygon):
        return canonical_ring(polygon[0]), tuple(props.get(k) for k in keys)

    for row in rows:
        props = row.get("properties") or {}
        geo = row.get("geometry") or {}
        if props.get("osm_type") != "relation" or geo.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        polys = [geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]
        for poly in polys:
            relations[key(props, poly)].append((str(props["osm_id"]), polygon_key(poly), len(polys)))
    if not relations:
        return aliases
    for row in rows:
        props = row.get("properties") or {}
        geo = row.get("geometry") or {}
        if props.get("osm_type") != "way" or geo.get("type") != "Polygon":
            continue
        uid = str(props["osm_id"])
        poly = geo["coordinates"]
        for relation, signature, n in relations.get(key(props, poly), ()):
            if n > 1:
                aliases[relation, signature] = "way/" + uid
            else:
                aliases[uid, polygon_key(poly)] = "relation/" + relation
    return aliases


class BuildingIndex:
    """Own a source outline exactly once. Keep geometry and height layers distinct."""

    def __init__(self, registry, rows):
        district = Path(registry).parent.parent
        city = district.parent.name
        self.aliases = reviewed_aliases(city, district.name, rows)
        self.members = member_aliases(rows) if city == "hangzhou" else {}
        if (city, district.name) in SAME_ENVELOPE:
            keep, drop = SAME_ENVELOPE[city, district.name]
            polygons = {
                f["properties"]["osm_id"]: f["geometry"]["coordinates"]
                for f in rows
                if f.get("properties", {}).get("osm_id") in (keep, drop)
                and f["properties"].get("osm_type") == "way"
                and f.get("geometry", {}).get("type") == "Polygon"
            }
            if len(polygons) == 2 and polygon_key(polygons[keep]) == polygon_key(polygons[drop]):
                self.members[str(drop), polygon_key(polygons[drop])] = "way/" + str(keep)
        if (city, district.name) == ("hangzhou", "xiaoshan"):
            # Nested 180 m trace represents the lower mass of Bodi C, whose
            # actual 280 m tower occupies the same volume from ground level.
            nested = {
                str(f["properties"]["osm_id"]): f["geometry"]
                for f in rows
                if str(f["properties"].get("osm_id")) in ("604681796", "604681815")
            }
            if len(nested) == 2 and all(g["type"] == "Polygon" for g in nested.values()):
                outer, inner = [nested[uid]["coordinates"][0] for uid in ("604681796", "604681815")]
                if all(p in outer or inside(p[0], p[1], outer) for p in inner):
                    self.members["604681815", polygon_key([inner])] = "way/604681796"

        self.neighbour = {str(k): v for k, v in BORDER_OWNER.get((city, district.name), {}).items()}
        self.seen = set()
        self.duplicates = []

    def accept(self, props, raw_id, poly):
        source = typed_id(props, raw_id)
        bare = str(raw_id).split("/")[-1]
        key = polygon_key(poly)
        if bare in self.neighbour and props.get("osm_type") == "way":
            owner, lon, lat = self.neighbour[bare]
            if min(math.hypot(x - lon, z - lat) for x, z in key[0]) < 0.0006:
                self.duplicates.append((source, "border", owner))
                return False
        if (bare, key) in self.members:
            self.duplicates.append((source, "member", self.members[bare, key]))
            return False
        if (bare, key) in self.aliases:
            self.duplicates.append((source, "same-shaft", self.aliases[bare, key]))
            return False
        # Detached shells of a multipolygon must not collide solely by ID.
        # Conversely, a stacked structure need not be a duplicate of its base.
        level = tuple(
            str(props.get(k, ""))
            for k in ("min_height", "building:min_level", "layer", "level", "building:part")
        )
        record = (source, key, level)
        if record in self.seen:
            self.duplicates.append((source, "repeat", source))
            return False
        self.seen.add(record)
        return True


def cutout_matches(props, raw_id, pts, ids, circles, *, holes=()):
    """Prefer explicit ownership. A radius-only landmark must be on its building.

    Require the landmark point to be inside the outer ring and outside any
    courtyard. The area centroid must also lie inside the candidate radius.
    This guards against deleting a row of shops beside a stadium or a bridge.
    """
    if typed_id(props, raw_id) in ids or raw_id in ids or str(raw_id).split("/")[-1] in ids:
        return True
    if not circles:
        return False
    cx, cz = ring_centre(pts)
    return any(
        math.hypot(cx - x, cz - z) <= r
        and inside(x, z, pts)
        and not any(inside(x, z, h) for h in holes if h)
        for x, z, r in circles
    )
