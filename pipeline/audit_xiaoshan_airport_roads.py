"""Read back published Xiaoshan airport vehicle routes, terrain and nearby GLBs.

Run from the repository root. No raw OSM files are needed. Check the animated
vehicle envelope on all edges belonging to its source ways, including any
portions not used by the six examples. Horizontal and vertical bounds are
conservative and specific to the simulation. They do not certify real roads.
"""

import hashlib
import json
import struct

import numpy as np
import shapely as sh
from build_xiaoshan_airfield import TerrainSampler
from build_xiaoshan_airport_roads import BASE, ROUTES, WORK, read, save


def triangles(path):
    """Read all primitives of a single untransformed local mesh."""
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + size])
    assert len(doc["nodes"]) == 1 and doc["nodes"][0].get("mesh") == 0, path
    assert not {"translation", "rotation", "scale", "matrix"}.intersection(doc["nodes"][0]), path

    def values(index):
        a = doc["accessors"][index]
        v = doc["bufferViews"][a["bufferView"]]
        dtype = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        cols = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        stride = np.dtype(dtype).itemsize
        return np.ndarray(
            (a["count"], cols),
            dtype=dtype,
            buffer=data,
            offset=28 + size + v.get("byteOffset", 0) + a.get("byteOffset", 0),
            strides=(v.get("byteStride", stride * cols), stride),
        )

    for prim in doc["meshes"][0]["primitives"]:
        assert prim.get("mode", 4) == 4
        xyz = values(prim["attributes"]["POSITION"])
        assert np.isfinite(xyz).all(), path
        yield xyz[values(prim["indices"]).reshape(-1, 3)].astype(float)


def graph(net, traffic):
    """Require shared OSM node IDs at turns, identical heights and forward-only travel."""
    assert net["schema"] == "theworld.road-network/v1"
    nodes = {row["id"]: row["position"] for row in net["nodes"]}
    assert len(nodes) == len(net["nodes"])
    assert set(ROUTES) == {r["id"] for r in net["routes"]}
    forward = {}
    used = {k for group in ROUTES.values() for k in group}
    active = []
    for edge in net["edges"]:
        uid = str(edge["osmWayId"])
        way = net["ways"][uid]
        pts = edge["pts"]
        assert pts[0] == nodes[edge["fromNode"]] and pts[-1] == nodes[edge["toNode"]], edge["id"]
        i, j = map(int, edge["id"].split("/")[-1].split("-"))
        assert i < j and pts[0] == way["points"][i] and pts[-1] == way["points"][j]
        assert edge["fromNode"] == f"node/{way['nodeIds'][i]}"
        assert edge["toNode"] == f"node/{way['nodeIds'][j]}"
        if uid in used:
            assert edge["oneway"] == 1 and way["oneway"] and edge["public"] and edge["access"] == "yes"
            assert edge["highway"] not in ("runway", "taxiway")
            forward[uid, i] = (j, pts)
            active.append(edge)
    for r in net["routes"]:
        rid = r["id"]
        route = next(v for v in traffic if v.get("id") == rid)
        assert all(route[k] == v for k, v in r.items()), rid
        assert r["oneway"] and r["laneOffsetM"] == 0 and r["speedMps"] > 0
        assert r["wayIds"] == ROUTES[rid] == [s["wayId"] for s in r["sections"]]
        prev = None
        xyz = []
        for sec in r["sections"]:
            uid = sec["wayId"]
            ids = net["ways"][uid]["nodeIds"]
            i, j = sec["startIndex"], sec["endIndex"]
            assert i < j and (prev is None or ids[i] == prev), (rid, uid)
            while i < j:
                i, pts = forward[uid, i]
                xyz.extend(pts[1:] if xyz else pts)
            assert i == j
            prev = ids[j]
        assert xyz == route["pts"], rid
    return active


def audit():
    manifest = read(BASE / "manifest.json")
    for filename, expected in manifest["airportRoadModel"]["assetsSHA256"].items():
        assert hashlib.sha256((BASE / "roads" / filename).read_bytes()).hexdigest() == expected, (
            filename
        )
    net = read(BASE / manifest["layers"]["roadNetwork"])
    ambient = read(BASE / manifest["layers"]["ambientPaths"])
    edges = graph(net, ambient["roads"])
    sampler = TerrainSampler(BASE, "mid")
    segs = []
    grade = 0.0
    gaps = []
    for edge in edges:
        p = np.asarray(edge["pts"])
        segs.extend(np.stack([p[:-1], p[1:]], axis=1))
        d = np.diff(p, axis=0)
        grade = max(grade, float(np.max(abs(d[:, 1]) / np.hypot(d[:, 0], d[:, 2]))))
        if not edge["tunnel"]:
            q = np.linspace(p[:-1], p[1:], 11).reshape(-1, 3)
            gaps.extend(q[:, 1] - sampler(q[:, [0, 2]]))
    assert grade < 0.071 and min(gaps) > -0.05, (grade, min(gaps))

    segs = np.asarray(segs)
    line_tree = sh.STRtree(sh.linestrings(segs[:, :, [0, 2]]))
    lower = segs[:, :, 1].min(axis=1) + 0.10
    upper = segs[:, :, 1].max(axis=1) + 2.05
    models = {"buildings/mid.glb": [0.0, 0.0, 0.0]}
    registry = read(BASE / "landmarks/registry.json")["landmarks"]
    for key in ("xiaoshan-intl-airport", "hz-xs-refined-096-1067775585"):
        item = next(row for row in registry if row["id"] == key)
        assert item["scale"] == 1 and item["yawDeg"] == 0
        x, z = sampler.enu.to_xz(item["lon"], item["lat"])
        models[item["file"]] = [x, item["baseAltM"], z]
    hits = {}
    for file, offset in models.items():
        hits[file] = 0
        for xyz in triangles(BASE / file):
            xyz += offset
            a, b = line_tree.query(sh.polygons(xyz[:, :, [0, 2]]), predicate="dwithin", distance=1.05)
            y = xyz[a, :, 1]
            hits[file] += int(np.sum((y.min(axis=1) <= upper[b]) & (y.max(axis=1) >= lower[b])))

    report = {
        **net["stats"],
        "checkedEdges": len(edges),
        "checkedSegments": len(segs),
        "maximumCheckedGrade": round(grade, 5),
        "minimumSurfaceGroundGapM": round(float(min(gaps)), 4),
        "groundSamples": len(gaps),
        "vehicleHalfWidthM": 1.05,
        "vehicleYRangeM": [0.10, 2.05],
        "triangleSegmentConflicts": hits,
    }
    save(WORK / "vehicle-clearance-report.json", report)
    print(json.dumps(report, indent=2))
    assert not any(hits.values()), hits


if __name__ == "__main__":
    audit()
