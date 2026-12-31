#!/usr/bin/env python3
"""Extract Lujiazui GeoJSON layers for scout_building_references.py and build_region.py.

Input: https://download.geofabrik.de/asia/china/shanghai/shanghai-261230.osm.pbf
Snapshot: 2026-12-30T21:21:26Z. Pass a cached copy via --pbf if rotated out.
SHA-256: e5c0866591d107b3bfdf1f715cb6f7e56296a475a469b834c5cd6acc40701b2b
© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright
Dependencies: osmium 4.4, shapely 2.2. From the repository root, run
python3 pipeline/prepare_pudong_osm.py --pbf path/to/shanghai-261230.osm.pbf
to generate raw-sources/pudong/osm/pudong.zip.
"""

import argparse
import json
import zipfile
from pathlib import Path

import osmium
import shapely as sh
from shapely.geometry import mapping


RAW = Path("raw-sources/pudong/osm")
BOUNDS = (121.488, 31.233, 121.508, 31.2488)
ROADS = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
    "residential", "service", "unclassified", "living_street",
}
TAGS = {
    "name", "name:zh", "name:en", "building", "building:levels", "height", "amenity",
    "tourism", "man_made", "roof:shape", "building:material", "building:colour",
    "highway", "layer", "bridge", "lanes", "oneway", "service", "water", "waterway",
}


def feature(geom, props):
    return {"type": "Feature", "properties": props, "geometry": mapping(geom)}


def height_rank(tags):
    # Compare tagged parts, preserving original metre/level values for the
    # compiler. Do not infer which component a multi-valued level tag belongs to.
    try:
        if "height" in tags:
            return float(tags["height"].removesuffix("m"))
        return 3.2 * float(tags.get("building:levels", 0))
    except ValueError:
        return 0


def building_layer(buildings, parts, simplify_m=1.5):
    tree = sh.STRtree([poly for poly, _ in parts])
    for poly, props in buildings.values():
        # A high-rise can have a low podium as its parent. Ignore small
        # rooftop details, except for a broadcast tower's antenna.
        candidates = []
        broadcast = props.get("man_made") == "communications_tower"
        if "height" not in props:
            for idx in sorted(tree.query(poly)):
                part, tags = parts[idx]
                if not broadcast and part.area < 0.08 * poly.area:
                    continue
                if height_rank(tags) > height_rank(props) and poly.covers(part.representative_point()):
                    candidates.append((part, tags))
        # For tall parts, union overlapping shaft tiers and omit the wider
        # podium. Disjoint shafts on a common base remain separate buildings.
        highest = max((height_rank(tags) for _, tags in candidates), default=0)
        outlines = [poly]
        if highest >= 80 and not broadcast:
            shafts = [p for p, t in candidates if height_rank(t) >= highest * 0.6]
            outlines = sh.get_parts(sh.union_all(shafts))
        for outline in outlines:
            center = outline.centroid
            attrs = {**props, "centroidLon": round(center.x, 7), "centroidLat": round(center.y, 7)}
            if candidates:
                inside = (t for p, t in candidates if outline.covers(p.representative_point()))
                top = max(inside, key=height_rank)
                attrs["heightSourcePart"] = top["osm_id"]
                attrs.update((k, top[k]) for k in ("height", "building:levels") if k in top)
            # 1.3–1.5 m in Shanghai, preserving topology and corner vertices.
            yield feature(outline.simplify(simplify_m / 111000) if simplify_m else outline, attrs)


def extract(source, bounds, channel_names=("黄浦江",), simplify_m=1.5):
    clip = sh.box(*bounds)
    sh.prepare(clip)
    # Assemble complete multipolygons *before* clipping, including river banks
    # whose nodes can be far outside this block.
    objects = (
        osmium.FileProcessor(source)
        .with_areas()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY | osmium.osm.AREA))
        .with_filter(osmium.filter.KeyFilter("building", "building:part", "highway", "natural", "waterway"))
    )
    factory = osmium.geom.WKBFactory()
    layers = {key: [] for key in ("building", "road", "water", "channel")}
    buildings, parts, channels = {}, [], {}
    for obj in objects:
        tags = obj.tags
        if obj.is_way():
            if tags.get("highway") in ROADS:
                if (tags.get("tunnel", "no") != "no" or tags.get("area") == "yes"
                        or tags.get("layer", "0").startswith("-") or tags.get("location") == "underground"):
                    continue
                layer = "road"
            elif (tags.get("waterway") in ("river", "canal", "stream") and tags.get("name")
                  and (channel_names is None or tags.get("name") in channel_names)):
                layer = "channel"
            else:
                continue
            geom = sh.from_wkb(factory.create_linestring(obj))
            osm_type, osm_id = "way", obj.id
        else:
            if tags.get("natural") == "water" or tags.get("waterway") == "riverbank":
                layer = "water"
            elif tags.get("building") or tags.get("building:part"):
                if tags.get("location") == "underground" or tags.get("building") in ("no", "underground", "roof"):
                    continue
                # Avoid grounding individual upper-storey shops and skywalks.
                if tags.get("level", "0") != "0" or tags.get("building:min_level", "0") != "0":
                    continue
                layer = "building"
            else:
                continue
            # libosmium can yield empty areas for invalid source rings.
            if obj.num_rings()[0] == 0:
                continue
            geom = sh.from_wkb(factory.create_multipolygon(obj))
            osm_type, osm_id = "way" if obj.from_way() else "relation", obj.orig_id()
        if not clip.intersects(geom):
            continue
        props = {"osm_type": osm_type, "osm_id": osm_id}
        props.update((k, v) for k, v in tags if k in TAGS)
        if layer == "building":
            for poly in geom.geoms:
                # Retain whole footprints near the edge. Building parts supply
                # height hints but must never be extruded over the parent.
                center = poly.centroid
                if not clip.covers(center):
                    continue
                if not tags.get("building"):
                    if tags.get("height") or tags.get("building:levels"):
                        parts.append((poly, props))
                elif poly.area * 95290 * 110860 >= 18:
                    # Both the multipolygon and its outer way can carry tags.
                    # Retain the relation geometry and inherit missing way tags.
                    ring = poly.exterior.normalize().wkb
                    attrs = props
                    if ring in buildings:
                        other, previous = buildings[ring]
                        if previous["osm_type"] == "relation":
                            poly, attrs = other, {**attrs, **previous}
                        else:
                            attrs = {**previous, **attrs}
                    buildings[ring] = poly, attrs
        else:
            for part in sh.get_parts(geom.intersection(clip)):
                if layer == "channel" and part.geom_type == "LineString":
                    channels.setdefault((props["name"], props["waterway"]), []).append((part, osm_id))
                elif layer == "road" and part.geom_type == "LineString":
                    layers[layer].append(feature(part, props))
                elif layer == "water" and part.geom_type == "Polygon":
                    layers[layer].append(feature(part, props))

    layers["building"] = list(building_layer(buildings, parts, simplify_m))
    for (name, kind), channel in channels.items():
        merged = sh.line_merge(sh.MultiLineString([line for line, _ in channel]))
        props = {"name": name, "waterway": kind, "osmWayIds": sorted({oid for _, oid in channel})}
        for line in sorted(sh.get_parts(merged), key=lambda p: -p.length):
            layers["channel"].append(feature(line, props))
    return layers, objects.header.get("osmosis_replication_timestamp")


def write_layers(out, folder, layers, timestamp):
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as archive:
        for layer, features in layers.items():
            payload = {"type": "FeatureCollection", "timestamp": timestamp, "features": features}
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            info = zipfile.ZipInfo(f"{folder}/{layer}.geojson")
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
            print(f"{layer}: {len(features)}")
    print(f"{out} — © OpenStreetMap contributors, ODbL 1.0, {timestamp}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pbf", type=Path, default=RAW / "shanghai.osm.pbf")
    parser.add_argument("--bounds", nargs=4, type=float, default=BOUNDS, metavar=("W", "S", "E", "N"))
    parser.add_argument("--out", type=Path, default=RAW / "pudong.zip")
    args = parser.parse_args()
    w, s, e, n = args.bounds
    if not (w < e and s < n):
        parser.error("Expected west < east and south < north")
    layers, timestamp = extract(args.pbf, args.bounds)
    write_layers(args.out, "pudong", layers, timestamp)


if __name__ == "__main__":
    main()
