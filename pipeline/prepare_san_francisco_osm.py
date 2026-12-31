#!/usr/bin/env python3
"""Compile SF pilot and optional metro GIS inputs from retained public snapshots.

Run from the repository root:
python pipeline/prepare_san_francisco_osm.py --fetch --metro --publish-inventories
Only a data-preparation step. The separate build_region.py creates all meshes.
Install Python packages osmium, pyarrow, shapely >= 2 and numpy.
"""
import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import osmium
import pyarrow.parquet as pq
import shapely as sh
from shapely.geometry import shape

from prepare_pudong_osm import ROADS, TAGS, feature, write_layers

BASE = Path("raw-sources/san-francisco")
CACHE = BASE / "planning"
METRO = (-122.49, 37.735, -122.38, 37.835)
PILOTS = {
    "civic-plaza": (-122.4214, 37.778, -122.4149, 37.7818),
    "pier-39": (-122.414, 37.807, -122.408, 37.812),
    "ferry-building": (-122.3995, 37.792, -122.388, 37.7986),
    "golden-gate-south": (-122.481, 37.805, -122.4704, 37.812),
}
# Municipal query windows include a margin for cross-source matching at edges.
CITY_WINDOWS = {
    "civic-center": (-122.423, 37.776, -122.414, 37.783),
    "fishermans-wharf": (-122.423, 37.805, -122.407, 37.813),
    "ferry-building-embarcadero": (-122.403, 37.789, -122.387, 37.8),
    "golden-gate-presidio": (-122.486, 37.804, -122.466, 37.835),
}
TIMESTAMP = "2026-12-26T00:00:00Z"
PBF = CACHE / "SanFrancisco.osm.pbf"
PBF_URL = "https://download.bbbike.org/osm/bbbike/SanFrancisco/SanFrancisco.osm.pbf"
PBF_SHA = "a6ba5f921ff87542eaca87cc3b676e374aaf9c67bbbd88e82895a94c6d03db7e"
RELEASE = "2026-12-16.0"
GROUPS = {32: [168, 169, 171], 33: [1, 3, 4, 5, 6, 7, 9, 12]}
STAC = f"https://stac.overturemaps.org/{RELEASE}/buildings/building/"
EXTRACT = sh.box(*METRO).buffer(.004)
sh.prepare(EXTRACT)
# Source pins protect against changes at rolling URLs, different releases and partial cache reads.
CITY_SHA = {
    "civic-center": "71aec434c0ae6935a038ced2b5028082c43f5f755a0b6f57dd4881787df71220",
    "fishermans-wharf": "1163fcc2e4b647f72495ffc5c92068948e21cea1f8a1b3bfcc1dd1dc6a08e79e",
    "ferry-building-embarcadero": "2aa18da0836e3a255f310b98723a4b7e78f1b7bc445b7aaca633e04afa9c91d0",
    "golden-gate-presidio": "b1dffd9dbac634af74a9cf215fa95c0e4462590a0ab7d71b409ca87e5a25e7d0",
}
GROUP_SHA = {
    (32, 168): "8d1f3adc01002c02a4cebb1b1eb6310c5aacf21b322a0cf0b86f642016cf522b",
    (32, 169): "72097173a430ed6c3d874aaa05b3005168ef9c6238798370af252d91bb1cc500",
    (32, 171): "479d89474951d9c6573d56b98aa3a21f069491866768fdd35953006a1574c3c6",
    (33, 1): "8f996b51325e585c6913b2af2be272d00bd85f1e5f77206686cbeccc0096be20",
    (33, 3): "d35111f0aed2266b7fec08c19a1dc214af32f9b441c48136d25b94f37070c591",
    (33, 4): "2e48958ab8cb6a6dc054d59050ef78530a1a9ed34983acbe92f14246a9d3d70e",
    (33, 5): "c42a126a84197fda68aa3432ae867e6c6fc090c2d9667cc1f9ffc34f9ea5468e",
    (33, 6): "59e133e680fa3ea1302302432f728943da030fec313fd6b10488c06564c0039f",
    (33, 7): "66768d1dc2671803218b504fa03a949d4a1976c8769c87bfd83cdcd184e140c1",
    (33, 9): "833c793e8f129f5da6e03aa2b4b9e3204c849cefcdfc28dfeeff8744960f85c1",
    (33, 12): "0b9d04d9d170d5a2b1bf446c7a942a8c22f977e8ea0057406b9b4b64858b1bce",
}
ART = Path("north-america/united-states/california/san-francisco")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def city_url(bounds):
    w, s, e, n = bounds
    ring = f"{w} {s}, {e} {s}, {e} {n}, {w} {n}, {w} {s}"
    return "https://data.sfgov.org/resource/ynuv-fyni.geojson?" + urlencode({
        "$select": "sf16_bldgid,shape,hgt_median_m,p2010_name",
        "$where": f"intersects(shape, 'POLYGON (({ring}))')", "$limit": 30000})


def fetch(url, start=None, stop=None):
    cmd = ["curl", "-fsSL", "--max-time", "90", "--retry", "3"]
    if start is not None:
        cmd.extend(["--range", f"{start}-{stop-1}"])
    raw = subprocess.check_output([*cmd, url])
    if start is not None and len(raw) != stop - start:
        raise ValueError(f"Unexpected range response from {url}")
    return raw


def fetch_bytes(url, start, end):
    def piece(pos):
        return fetch(url, pos, min(end, pos + 1048576))

    with ThreadPoolExecutor(max_workers=5) as pool:
        return b"".join(pool.map(piece, range(start, end, 1048576)))


def group_range(pf, index):
    meta = pf.metadata.row_group(index)
    first, last = meta.column(0), meta.column(meta.num_columns - 1)
    start = first.dictionary_page_offset or first.data_page_offset
    stop = (last.dictionary_page_offset or last.data_page_offset) + last.total_compressed_size
    return start, stop


def download_inputs():
    """Fill a missing cache. Rolling providers may require a retained copy of the original bytes."""
    CACHE.mkdir(parents=True, exist_ok=True)
    if not PBF.exists():
        raw = fetch_bytes(PBF_URL, 0, 33882516)
        if sha(raw) != PBF_SHA:
            raise ValueError(f"Retain BBBike snapshot {TIMESTAMP}, SHA-256 {PBF_SHA}. Rolling URL changed.")
        PBF.write_bytes(raw)
    for name, bounds in CITY_WINDOWS.items():
        path = CACHE / f"{name}.geojson"
        if not path.exists():
            raw = fetch(city_url(bounds))
            if sha(raw) != CITY_SHA[name]:
                raise ValueError(f"Restore the retained DataSF response for {name}. Source bytes changed.")
            path.write_bytes(raw)
    for index, groups in GROUPS.items():
        path = CACHE / f"part{index}.parquet"
        if path.exists():
            continue
        part = f"{index:05}"
        asset = json.loads(fetch(f"{STAC}{part}/{part}.json"))["assets"]["aws"]
        url, size = asset["href"], asset["file:size"]
        # Preserve original offsets in a sparse file. No unselected row group is read.
        footer = fetch_bytes(url, size - 1600000, size)
        if footer[-4:] != b"PAR1" or int.from_bytes(footer[-8:-4], "little") > len(footer)-8:
            raise ValueError(f"Unexpected parquet footer in {url}")
        tmp = path.with_suffix(".partial")
        with tmp.open("wb") as out:
            out.write(b"PAR1")
            out.seek(size - len(footer))
            out.write(footer)
        with pq.ParquetFile(tmp) as pf, tmp.open("r+b") as out:
            for k in groups:
                start, stop = group_range(pf, k)
                raw = fetch_bytes(url, start, stop)
                if sha(raw) != GROUP_SHA[index, k]:
                    raise ValueError(f"Changed Overture row group {index}/{k}")
                out.seek(start)
                out.write(raw)
        tmp.replace(path)


def inside(x, y, b):
    return b[0] <= x < b[2] and b[1] <= y < b[3]


def row(uid, geom, tags):
    if not geom.is_valid:
        geom = sh.make_valid(geom)
    point = geom.centroid
    return uid, geom, point.x, point.y, tags


def read_osm():
    if sha(PBF.read_bytes()) != PBF_SHA:
        raise ValueError("BBBike is a rolling URL. Restore the archived PBF or re-audit a new release.")
    objects = (osmium.FileProcessor(PBF).with_areas()
               .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA | osmium.osm.WAY))
               .with_filter(osmium.filter.KeyFilter("building", "building:part", "natural", "man_made", "route", "highway")))
    if objects.header.get("osmosis_replication_timestamp") != TIMESTAMP:
        raise ValueError("Unexpected PBF header")
    factory = osmium.geom.WKBFactory()
    footprints = {}
    excluded = []
    vectors = {k: [] for k in ("coast", "piers", "water", "route", "road")}
    for obj in objects:
        t = obj.tags
        if obj.is_way():
            if t.get("natural") == "coastline":
                kind = "coast"
            elif t.get("route") == "ferry":
                kind = "route"
            elif t.get("highway") in ROADS:
                if (t.get("tunnel", "no") != "no" or t.get("layer", "0").startswith("-")
                        or t.get("location") == "underground" or t.get("area") == "yes"):
                    continue
                kind = "road"
            else:
                continue
            geom = sh.from_wkb(factory.create_linestring(obj))
            key = f"way/{obj.id}"
        else:
            if not obj.num_rings()[0]:
                continue
            geom = sh.from_wkb(factory.create_multipolygon(obj))
            if not EXTRACT.intersects(geom):
                continue
            key = ("way/" if obj.from_way() else "relation/") + str(obj.orig_id())
            reason = None
            if t.get("building") in ("no", "underground", "roof"):
                reason = "building=" + t.get("building")
            elif t.get("building") and t.get("location") == "underground":
                reason = "location=underground"
            elif not t.get("building") and t.get("building:part"):
                reason = "building:part only"
            if reason:
                for part in geom.geoms:
                    pt = part.centroid
                    excluded.append((key, pt.x, pt.y, reason))
            if t.get("building") and not reason:
                for p in geom.geoms:
                    ring = p.exterior.normalize().wkb
                    if ring in footprints:
                        other = footprints[ring]
                        if other[0].startswith("relation/"):
                            excluded.append((key, other[2], other[3], "same exterior as " + other[0]))
                            continue
                        excluded.append((other[0], other[2], other[3], "same exterior as " + key))
                    fields = TAGS | {"addr:housenumber", "addr:street", "building:use", "building:part",
                                     "start_date", "historic", "source:height"}
                    footprints[ring] = row(key, p, {k: v for k, v in t if k in fields})
            if t.get("man_made") == "pier":
                kind = "piers"
            elif t.get("natural") == "water":
                kind = "water"
            else:
                continue
        if EXTRACT.intersects(geom):
            vectors[kind].append((geom, key, dict(t)))
    return list(footprints.values()), vectors, excluded


def overture():
    records = []
    digests = []
    for index, groups in GROUPS.items():
        path = CACHE / f"part{index}.parquet"
        pf = pq.ParquetFile(path)
        # Sparse cached files contain only these complete row groups and the parquet footer.
        for ix in groups:
            start, stop = group_range(pf, ix)
            with path.open("rb") as stream:
                stream.seek(start)
                digest = sha(stream.read(stop - start))
            if digest != GROUP_SHA[index, ix]:
                raise ValueError(f"Unexpected Overture row group bytes {index}/{ix}")
            digests.append({"part": index, "rowGroup": ix, "byteRangeInclusive": [start, stop-1], "sha256": digest})
        table = pf.read_row_groups(groups, columns=["id", "geometry", "names", "height", "sources",
                                                   "class", "subtype", "num_floors", "is_underground"])
        points = sh.centroid(sh.from_wkb(table["geometry"].to_numpy()))
        rows = table.take(np.flatnonzero(sh.contains(EXTRACT, points))).to_pylist()
        for props in rows:
            uid = "gers/" + props.pop("id")
            records.append(row(uid, sh.from_wkb(props.pop("geometry")), props))
    return records, digests


def municipal():
    shapes, files = {}, []
    for name, bounds in CITY_WINDOWS.items():
        data = (CACHE / f"{name}.geojson").read_bytes()
        if sha(data) != CITY_SHA[name]:
            raise ValueError(f"Changed DataSF source {name}")
        items = json.loads(data)["features"]
        if len(items) >= 30000:
            raise ValueError("Paginate DataSF query")
        for f in items:
            t = f["properties"]
            uid = "datasf/" + t["sf16_bldgid"]
            shapes[uid] = row(uid, shape(f["geometry"]), t)
        files.append({"name": name, "url": city_url(bounds), "sha256": sha(data), "rows": len(items)})
    return list(shapes.values()), files


def deconflict(base, added):
    """Suppress cross-source duplicates by overlap of at least 20% of the smaller footprint."""
    tree = sh.STRtree([r[1] for r in base])
    kept, overlaps = [], {}
    for record in added:
        uid, poly, _, _, _ = record
        idx = tree.query(poly, predicate="intersects")
        if len(idx):
            matches = tree.geometries.take(idx)
            proportion = sh.area(sh.intersection(poly, matches)) / np.minimum(poly.area, sh.area(matches))
            if np.any(proportion >= .2):
                overlaps[uid] = sorted({base[i][0] for i in idx[proportion >= .2]})
                continue
        kept.append(record)
    return kept, overlaps


def properties(uid, tags):
    kind, suffix = uid.split("/", 1)
    if kind in ("way", "relation"):
        return dict(tags, uid=uid, osm_id=int(suffix), osm_type=kind)
    return dict(tags, uid=uid, id=uid, building="yes")


def osm_import_id(ref):
    prefix, number = ref[0], ref[1:].split("@")[0]
    return {"w": "way", "r": "relation", "n": "node"}[prefix] + "/" + number


def metro_heights(out, records, imported):
    """Join historical OSM IDs to current footprints for height only, with a spatial check."""
    counts = Counter(r[0].split("/")[-1] for r in records)
    heights = {}
    for gers, geom, _, _, t in imported:
        osm = t["sources"][0]
        if osm["dataset"] != "OpenStreetMap" or not osm.get("record_id") or not t.get("height"):
            continue
        for source in t["sources"][1:]:
            if source["property"] == "/properties/height":
                heights[osm_import_id(osm["record_id"])] = (gers, geom, t["height"], osm, source)
    accepted, rejected, providers = {}, Counter(), Counter()
    for uid, footprint, _, _, tags in records:
        if uid not in heights or tags.get("height") or tags.get("building:levels"):
            continue
        suffix = uid.split("/")[-1]
        gers, geom, height, osm, source = heights[uid]
        if counts[suffix] != 1:
            rejected["nonUniqueId"] += 1
            continue
        if height <= 0 or not math.isfinite(height):
            rejected["invalidHeight"] += 1
            continue
        iou = footprint.intersection(geom).area / footprint.union(geom).area
        if iou < .8:
            rejected["intersectionOverUnionBelow0.8"] += 1
            continue
        if source["dataset"] == "Microsoft ML Buildings" and (source.get("confidence") or 0) < .8:
            rejected["confidenceBelow0.8"] += 1
            continue
        if source["dataset"] not in ("USGS Lidar", "Microsoft ML Buildings"):
            raise ValueError("Check license of unrecognized height provider")
        accepted[suffix] = dict(
            heightM=height, heightSource=f"Overture Maps {RELEASE} / {source['dataset']}",
            uid=uid, gersId=gers, osmRecord= osm["record_id"], osmSnapshot= osm["version"],
            intersectionOverUnion=round(iou, 6), source=source,
        )
        providers[source["dataset"]] += 1
    path = out / "supplemental-heights.json"
    dump(path, {"overrides": accepted})
    return dict(
        table=str(path), sha256=sha(path.read_bytes()), providers=dict(providers),
        candidates=len(accepted) + sum(rejected.values()), accepted=len(accepted), rejected=dict(rejected),
        selection="Only OSM features without height or levels, one matching ID, footprint IoU >= 0.8 and positive height. Microsoft ML confidence >= 0.8. These are estimates.",
        credit="U.S. Geological Survey (USGS Lidar, U.S. public domain), Microsoft ML Buildings (ODbL-1.0), via Overture Maps Foundation",
        usgs="https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
    )


def sea(clip, lines):
    """OSM coastlines run with water to the right. Vote using directed segment lengths."""
    if not lines:
        return sh.Polygon()
    segments = []
    for line in lines:
        for section in sh.get_parts(line):
            if section.geom_type != "LineString":
                continue
            a = np.asarray(section.coords)
            direction = np.diff(a, axis=0)
            length = np.linalg.norm(direction, axis=1)
            right = np.stack([direction[:, 1], -direction[:, 0]], axis=1)
            samples = (a[:-1] + a[1:]) / 2 + right / np.maximum(length[:, None], 1e-10) * 1e-8
            segments.extend(zip(sh.points(samples), length))
    faces = sh.polygonize(sh.get_parts(sh.union_all([clip.boundary, *lines])))
    pts, lengths = zip(*segments)
    water = []
    for face in faces.geoms:
        sh.prepare(face)
        votes = np.sum(np.asarray(lengths)[sh.contains(face, pts)])
        if votes > face.boundary.difference(clip.boundary).length / 2:
            water.append(face)
    if not water:
        raise ValueError("No bay polygon found")
    return sh.union_all(water)


def layers_for(out, bounds, vectors):
    clip = sh.box(*bounds)
    sh.prepare(clip)
    layers = {key: [] for key in ("building", "road", "water", "channel")}
    clipped = {}
    for kind, records in vectors.items():
        selected = [(g, uid, t) for g, uid, t in records if clip.intersects(g)]
        if kind != "road":
            aux = [dict(feature(g, t), id=uid) for g, uid, t in selected]
            (out / f"{kind}.geojson").write_text(json.dumps(dict(type="FeatureCollection", features=aux)))
        clipped[kind] = [(sh.make_valid(g).intersection(clip), uid, t) for g, uid, t in selected]
    bay = sea(clip, [g for g, _, _ in clipped["coast"]])
    pier = sh.union_all([g for g, _, _ in clipped["piers"]])
    water = sh.union_all([bay] + [g for g, _, _ in clipped["water"]]).difference(pier)
    for part in sh.get_parts(water):
        if part.geom_type == "Polygon" and part.area > 0:
            layers["water"].append(feature(part, {"natural": "water", "source": "OSM coastline / inland water"}))
    for src, dest in (("road", "road"), ("route", "channel")):
        for geom, uid, t in clipped[src]:
            if src == "route":
                geom = geom.intersection(water)
            for part in sh.get_parts(geom):
                if part.geom_type == "LineString" and part.length > 0:
                    layers[dest].append(feature(part, properties(uid, {k: v for k, v in t.items() if k in TAGS | {"route"}})))
    print("Water fraction", round(water.area / clip.area, 4), flush=True)
    return layers


def build(slug, bounds, vectors, datasets, sources):
    out = BASE / slug / "osm"
    out.mkdir(exist_ok=True, parents=True)
    layers = layers_for(out, bounds, vectors)
    records, ov, city, overlap, excluded = datasets
    selected = [r for r in records if inside(r[2], r[3], bounds)]
    counts = Counter()
    inventory, overrides = [], {}
    for uid, poly, x, y, tags in selected:
        kind, suffix = uid.split("/", 1)
        source = kind if kind in ("gers", "datasf") else "osm"
        counts[source] += 1
        props = properties(uid, tags)
        props.update(centroidLon=x, centroidLat=y)
        if source == "gers" and tags["names"]:
            props["name"] = tags["names"]["primary"]
        layers["building"].append(feature(poly, props))
        h = None
        if source == "datasf":
            h = float(tags["hgt_median_m"] or 0)
            label = "DataSF ynuv-fyni hgt_median_m (historic model)"
        elif source == "gers":
            h = tags["height"]
            label = "Overture Maps " + RELEASE + " / " + tags["sources"][0]["dataset"]
        if h and h > 0:
            overrides[suffix] = dict(heightM=h, heightSource=label)
        if slug == "metro":
            continue
        flags = []
        if h is not None and h < 2:
            flags.append("Low or near-grade surface. Preserve measured height. No landmark credit.")
        if poly.area*88000*111000 < 18:
            flags.append("Small footprint retained")
        if props.get("building") in ("tent", "ship"):
            flags.append("Temporary or floating structure. No landmark credit.")
        if uid in ("way/1560010162", "way/1560010163", "way/1560010164", "way/1560010165", "way/1560010167"):
            flags.append("Bridge structure, ineligible for building landmark credit.")
        if uid == "way/25814380":
            flags.append("Toll canopy with 0.01 m OSM height and separate booths below.")
        if uid in ("datasf/201006.0005521", "datasf/201006.0008789"):
            flags.append("Historic municipal centroid over current open water. Check deck or later removal.")
        if uid == "relation/6247445":
            flags.append("One of five components of the same battery complex.")
        if uid in ("way/588363943", "way/588365127", "way/1177704958"):
            flags.append("Lower complex footprint with upper structures mapped separately.")
        inventory.append(dict(uid=uid, centroid=[x,y], approximateAreaM2=round(poly.area*88000*111000,2),
                              geometrySha256=sha(sh.to_wkb(poly, byte_order=1)), tags=tags, review=flags))
    path = out / f"{slug}.zip"
    write_layers(path, slug, layers, TIMESTAMP)
    omitted = [(uid, x, y, reason) for uid,x,y,reason in excluded if inside(x,y,bounds)]
    ov_rows = [r for r in ov if inside(r[2],r[3],bounds)]
    import_counts = Counter(r[4]["sources"][0]["dataset"] for r in selected if r[0].startswith("gers/"))
    info = dict(slug=slug, bounds=bounds, sourceArchive=str(path), sha256=sha(path.read_bytes()),
                counts={k:len(v) for k,v in layers.items()}, origins=dict(counts),
                rawOverture=len(ov_rows), supplementaryOverture=dict(import_counts),
                osmRejections=dict(Counter(r[-1] for r in omitted)),
                rawDataSF=sum(inside(r[2], r[3], bounds) for r in city),
                command="python pipeline/prepare_san_francisco_osm.py --fetch --metro --publish-inventories",
                environment="osmium 4.4.0, pyarrow 27.0.0, shapely 2.2.0, numpy 2.6.0",
                retention="Use cached source bytes in raw-sources/san-francisco/planning. BBBike and DataSF URLs roll. A changed response requires restoring the matching snapshot or a fresh audit.",
                selection=[
                    "WGS84 centroid in [west,east) and [south,north). Keep complete polygons, including tiny and ancillary candidates, without truncating the denominator.",
                    "Use current OSM buildings. Keep distinct components, consolidating identical exterior rings. Ignore part-only, roof-only, underground and explicitly negated records.",
                    "Prefer the direct PBF over Overture's older OSM feed. Add other above-ground Overture footprints, then historic municipal polygons in pilot windows, only when overlap stays below 20% of the smaller footprint against every preceding source.",
                    "The candidate denominator includes uncertain historic records, podiums, floating or temporary structures and bridge parts. Only independently identified physical buildings can earn landmark credit.",
                    "Polygonize the right side of directed OSM coastlines. Include inland waters and subtract piers. Clip surface road centerlines to boundaries and ferry lines to water."],
                sources=sources)
    if slug == "metro":
        info["supplementalHeights"] = metro_heights(out, selected, ov)
    dump(out/"attribution.json", info)
    dump(out/"height-overrides.json", {"overrides": overrides})
    if slug != "metro":
        ids = {r[0] for r in ov + city if inside(r[2],r[3],bounds)}
        imports = {}
        for uid, _, _, _, props in ov_rows:
            src = props["sources"][0]
            if src["dataset"] == "OpenStreetMap":
                imports[uid] = src.get("record_id")
            elif props["is_underground"]:
                imports[uid] = "underground"
        known = {r[0] for r in selected} | {r[0] for r in omitted}
        unknown = {osm_import_id(ref) for ref in imports.values() if ref != "underground"} - known
        if unknown:
            raise ValueError(f"{slug}: review unmatched older OSM imports {unknown}")
        unresolved = ids - known - imports.keys() - overlap.keys()
        if unresolved:
            raise ValueError(f"{slug}: candidates have no documented disposition {unresolved}")
        info.update(minimumDistinctLandmarks=math.ceil(len(inventory)/20),
                    distinctSourceObjects=len({f["uid"] for f in inventory}),
                    geometryHash="SHA-256 of WGS84 WKB, little endian, before mesh cleaning",
                    candidates=inventory,
                    omittedOsm=[dict(uid=k, centroid=[x,y], reason=r) for k,x,y,r in omitted],
                    supersededOvertureImports=imports,
                    mergedSourceIds={k:v for k,v in overlap.items() if k in ids})
        dump(out/"inventory.json", info)
    print(slug, counts, info["sha256"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metro", action="store_true", help="Also export the continuous city context")
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned inputs")
    parser.add_argument("--publish-inventories", action="store_true", help="Write pilot provenance to region folders")
    args = parser.parse_args()
    if args.fetch:
        download_inputs()
    osm, vectors, excluded = read_osm()
    ov, digests = overture()
    city, files = municipal()
    # The Overture release imports an older OSM extract. Never import those records twice.
    other = [r for r in ov if r[4]["sources"][0]["dataset"] != "OpenStreetMap" and not r[4]["is_underground"]]
    extra, matched = deconflict(osm, other)
    supplemental, matched_city = deconflict(osm + extra, city)
    # Municipal additions cover only detailed blocks. This keeps their exact features in the metro extract too.
    retained = [r for r in supplemental if any(inside(r[2],r[3],b) for b in PILOTS.values())]
    data = osm + extra + retained, ov, city, matched | matched_city, excluded
    print("Non-OSM contributors", Counter((r[4]["sources"][0]["dataset"],r[4]["sources"][0]["license"]) for r in extra), flush=True)
    sources = [
        dict(name="© OpenStreetMap contributors via BBBike", url=PBF_URL,
             license="ODbL-1.0", attribution="https://www.openstreetmap.org/copyright", timestamp=TIMESTAMP,
             sha256=PBF_SHA),
        dict(name="Overture Maps Foundation Buildings", release=RELEASE, url=STAC+"collection.json",
             license="ODbL-1.0", attribution="https://docs.overturemaps.org/attribution/",
             groups=digests,
             providers=[dict(name="Microsoft ML Buildings", version="2026-12-04", license="ODbL-1.0",
                             url="https://github.com/microsoft/GlobalMLBuildingFootprints"),
                        dict(name="Esri Community Maps", version="2026-09-29", license="CC-BY-4.0",
                             coverage="Only in city context", url="https://docs.overturemaps.org/attribution/")]),
        dict(name="City and County of San Francisco Building Footprints", license="PDDL-1.0",
             url="https://data.sfgov.org/api/views/ynuv-fyni.json", dataAsOf="2023-09-11",
             note="Historic 2010 model. Supplements only within the four detailed blocks.", queries=files)]
    for slug, bounds in PILOTS.items():
        build(slug, bounds, vectors, data, sources)
        if args.publish_inventories:
            target = ART / slug / "building/references/footprint-inventory.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((BASE / slug / "osm/inventory.json").read_bytes())
    if args.metro:
        build("metro", METRO, vectors, data, sources)


if __name__ == "__main__":
    main()
