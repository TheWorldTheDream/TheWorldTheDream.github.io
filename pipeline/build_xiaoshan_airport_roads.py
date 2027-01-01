"""Prepare and verify the road network serving Hangzhou Xiaoshan Airport from OSM.

Run from the repository root with NumPy, Shapely 2 and pyosmium. Store the
dated Geofabrik extract at PBF. With --extract --portals-only, create the
OSM cache and cutting profiles before building the airfield. Then compile
the road package against a finished terrain-mid.glb using --terrain. The
default output is an ignored staging directory at the district's path depth,
so the shared PBR references carry across without rewriting the GLB.

The public graph has two representations. The ways preserve OSM node order
and drive the route ledger. The edges split at shared IDs and include the
additional elevation and curvature samples used for the road mesh. Crossing
in plan never introduces a traffic junction. The graph does not route
vehicles through aircraft taxiways, private service roads or parking basements.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import itertools
import json
import math
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import build_region as br
import numpy as np
import shapely as sh

BASE = Path("asia/china/zhejiang/hangzhou/xiaoshan")
RAW = Path("raw-sources/hangzhou/xiaoshan")
WORK = RAW / "airport-roads"
PBF = Path("raw-sources/pbf-cache/zhejiang.osm.pbf")
HASH = "e92ababfd84cdf09911cd15ff931e6f47414ab2d9544db7f0954212e99abb227"
URL = "https://download.geofabrik.de/asia/china/zhejiang/zhejiang-261231.osm.pbf"
AREA = (120.381, 30.212, 120.460, 30.260)
CORE = (120.393, 30.219, 120.452, 30.251)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, d, mini=False):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(
            d,
            allow_nan=False,
            ensure_ascii=False,
            indent=None if mini else 2,
            separators=(",", ":") if mini else None,
        )
        + "\n",
        encoding="utf8",
    )


def extract():
    import osmium as osm

    if hashlib.sha256(PBF.read_bytes()).hexdigest() != HASH:
        raise ValueError("Expected the frozen Zhejiang extract")
    ways = {}
    w, s, e, n = AREA
    for way in osm.FileProcessor(PBF).with_locations().with_filter(osm.filter.KeyFilter("highway")):
        if not way.is_way():
            continue
        hw = way.tags.get("highway")
        if hw not in br.ROAD_STYLES or hw in ("runway", "taxiway") or way.tags.get("area") == "yes":
            continue
        if not any(o.location.valid() and w <= o.lon <= e and s <= o.lat <= n for o in way.nodes):
            continue
        ways[str(way.id)] = {
            "tags": dict(way.tags),
            "node": [o.ref for o in way.nodes],
            "coords": [[o.lon, o.lat] for o in way.nodes],
        }
    restrictions = []
    for r in osm.FileProcessor(PBF, osm.osm.RELATION).with_filter(osm.filter.KeyFilter("restriction")):
        if any(str(m.ref) in ways for m in r.members):
            restrictions.append(
                {
                    "id": r.id,
                    "tags": dict(r.tags),
                    "members": [[m.role, m.ref, m.type] for m in r.members],
                }
            )
    save(WORK / "source.json", {"ways": ways, "restrictions": restrictions}, True)
    print("Extracted", len(ways), "road ways and", len(restrictions), "turn restrictions")


def make_portals(ways, enu):
    rows = []
    pairs = {
        "1450077529": False,
        "1472465215": True,
        "1450077528": True,
        "1472465214": False,
        "1160870822": False,
        "1125170685": True,
        "964560411": False,
        "1159627648": True,
        "1159627649": False,
        "964560415": True,
    }
    for uid, reverse in pairs.items():
        points = ways[uid]["coords"]
        avenue = ways[uid]["tags"].get("name") == "空港大道"
        depth = 6.6 if avenue else 6.0
        if not avenue:
            path = points if reverse else points[::-1]
            p, q = path[:2]
            frac = 105 / math.dist(enu.to_xz(*p), enu.to_xz(*q))
            assert frac < 1
            points = [p, [round(x + frac * (y - x), 8) for x, y in zip(p, q)]]
            if not reverse:
                points.reverse()
        width = 13.3 if avenue else 8.7 if ways[uid]["tags"].get("name") == "翔越路" else 7.05
        rows.append(
            {
                "way": int(uid),
                "startDepthM": depth if reverse else 0.0,
                "endDepthM": 0.0 if reverse else depth,
                "portalWidthM": width,
                "coordinates": points,
            }
        )
    data = {"source": URL, "portalWidthM": 13.3, "fullDepthM": 6.6, "portals": rows}
    save(WORK / "portal.json", data)
    return rows


# The same mapped roadway must be followed through every native junction. Each
# route specifies OSM ways in travel order. Joint nodes are discovered, never
# snapped across two roads crossing on different storeys.
WEST_IN = [
    "154103674",
    "154103686",
    "154103654",
    "606764854",
    "1031658314",
    "1031658315",
    "1031658318",
    "224315046",
    "606764862",
    "1417034020",
    "1450077529",
    "415809227",
    "1472465215",
    "1017536018",
]
WEST_OUT = [
    "1017536019",
    "1472465214",
    "154155095",
    "1450077528",
    "1417034019",
    "415809222",
    "606764863",
    "1031658317",
    "1031658316",
    "1031658313",
    "606764853",
    "154103693",
    "154103671",
]
T4 = ["776027488", "776027496", "1573934260", "776027496", "776027487"]
EAST = [
    "776027488",
    "1110195497",
    "776027489",
    "1160568081",
    "1573936744",
    "1160568083",
    "232127420",
    "1160568083",
    "1573934262",
    "232127419",
    "1110195495",
    "1160033924",
    "1309018162",
    "1110195493",
    "776027487",
]
RAMP_UP = ["1159627653", "1159627652", "776027496", "776027487"]
RAMP_DOWN = ["776027488", "776027496", "1573934260", "776027490", "776027491"]
ROUTES = {
    "s4-t4-s4": WEST_IN + T4 + WEST_OUT,
    "s4-east-curb-s4": WEST_IN + EAST + WEST_OUT,
    "s4-east-through-s4": WEST_IN + EAST[:6] + EAST[8:] + WEST_OUT,
    "xiangyue-t4-bypass": RAMP_UP + WEST_OUT[:8],
    "s4-t4-hangjing": WEST_IN[7:] + RAMP_DOWN,
    "t4-return-ramp": WEST_IN[7:] + ["776027488", "776027496", "1017536021"] + EAST + WEST_OUT[:8],
}
TUNNELS = {"154155095", "415809227", "207883512", "964560414", "964560416"}
WIDTH = {
    "1573934260": 13.8,
    "776027496": 11.5,
    "232127420": 10.8,
    "1160568083": 12.8,
    "776027487": 13.8,
    "776027488": 13.8,
    "1573934262": 11.2,
    "1573936744": 11.2,
    "964560414": 5.9,
    "964560416": 5.9,
    "207883512": 7.1,
    "415809227": 11.25,
    "154155095": 11.25,
    "1160870822": 7.1,
    "1125170685": 7.1,
    "964560411": 5.9,
    "1159627648": 5.9,
    "964560415": 5.9,
    "1159627649": 5.9,
}
# Profile values in ENU metres. Endpoints are pinned to the actual graph node,
# not to the nearest piece of geometry. Heights are estimates, not surveys.
CURB_T4 = 20.20
CURB_EAST = 16.10
BRANCH = 16.85
DECK = {
    "776027488": [(0, None), (158, BRANCH), (411, BRANCH), (None, None)],
    "776027487": [(0, None), (117, BRANCH), (337, BRANCH), (None, None)],
    "776027496": [(0, BRANCH), (320, CURB_T4), (865, CURB_T4), (None, BRANCH)],
    "1573934260": [(0, CURB_T4), (None, CURB_T4)],
    "1017536021": [(0, CURB_T4), (None, BRANCH)],
    "776027490": [(0, CURB_T4), (None, None)],
    "1159627652": [(0, None), (None, CURB_T4)],
    "1160568083": [(0, CURB_EAST), (None, CURB_EAST)],
    "232127420": [(0, CURB_EAST), (None, CURB_EAST)],
    "1573936744": [(0, None), (None, CURB_EAST)],
    "1573934262": [(0, CURB_EAST), (62, CURB_EAST), (None, None)],
}
S4_BRIDGES = set(WEST_IN[:7] + WEST_OUT[-6:])
PUBLIC = set().union(*ROUTES.values())
RING_JUNCTION = {"154103633", "154103638", "154103649", "154103655", "606764856", "1125165728"}


def selected(ways):
    box = sh.box(*CORE)
    native = {}
    for uid, w in ways.items():
        t = w["tags"]
        if uid not in PUBLIC | RING_JUNCTION and not sh.LineString(w["coords"]).intersects(box):
            continue
        if (
            t.get("access") in ("no", "private")
            or t.get("motorcar") in ("no", "private")
            or t.get("vehicle") == "no"
        ):
            continue
        if t.get("psv") == "designated" or t.get("taxi") == "designated":
            continue
        # Basement parking stubs and private airside tunnels are deliberately
        # omitted from the public surface. S4 underpasses run below existing bridges.
        if (t.get("tunnel") or t.get("layer", "").startswith("-")) and uid not in TUNNELS | {
            "1031658312",
            "816335966",
        }:
            continue
        if t.get("service") in ("driveway", "alley") and uid not in PUBLIC:
            continue
        hw = t["highway"]
        width = WIDTH.get(uid)
        if not width:
            width = {
                "service": 4.2,
                "unclassified": 5.8,
                "residential": 5.5,
                "tertiary": 7.6,
                "tertiary_link": 6.8,
                "primary_link": 7.4,
                "primary": 10.8,
                "motorway": 13.8,
                "motorway_link": 7.4,
            }.get(hw, br.ROAD_STYLES[hw][0] * 2)
            if t.get("name") == "空港大道" and hw == "primary":
                width = 11.25
            if t.get("lanes", "").isdigit():
                width = 3.35 * int(t["lanes"]) + 0.45
        w["width"] = width
        native[uid] = w
    return native


def directions(w):
    t = w["tags"]
    return t.get(
        "oneway", "yes" if t["highway"] == "motorway" or t.get("junction") == "roundabout" else "no"
    ) in ("yes", "true", "1")


def node_path(network, keys):
    # Allow two parallel branches to diverge then rejoin on the same original way.
    path = [(keys[0], 0)]
    for u, v in itertools.pairwise(keys):
        a, b = network[u]["node"], network[v]["node"]
        junction = [
            (i, b.index(o))
            for i, o in enumerate(a)
            if o in b and i > path[-1][1] and b.index(o) < len(b) - 1
        ]
        if len(junction) != 1:
            raise ValueError(f"Expected one directed OSM joint {u}->{v}: {junction}")
        end, start = junction[0]
        path[-1] = (*path[-1], end)
        path.append((v, start))
    path[-1] = (*path[-1], len(network[keys[-1]]["node"]) - 1)
    return path


def profiles(net, ground, enu, portal_rows, provisional):
    portals = {str(p["way"]): p for p in portal_rows}
    samples = defaultdict(list)
    for uid, w in net.items():
        xz = np.array([enu.to_xz(*p) for p in w["coords"]])
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xz, axis=0), axis=1))]
        step = 7 if uid in PUBLIC or uid in TUNNELS or uid in portals else 18
        station = np.unique(np.r_[d, np.arange(0, d[-1], step)])
        # Retain every original node, including short ramp end pieces.
        station = np.array([s for s in station if (s in d or min(abs(d - s)) > 1)])
        xy = np.column_stack([np.interp(station, d, xz[:, k]) for k in (0, 1)])
        grade = ground(xy)
        y = grade + 0.32
        if uid in ("154103654", "154103686", "154103693", "606764853"):
            # S4 toll lanes are at grade. Ease out from/to adjoining viaducts.
            distance = station if uid in ("154103686", "606764853") else d[-1] - station
            y += 5.58 * np.clip(1 - distance / 142, 0, 1)
        elif uid in DECK:
            pairs = [
                (s if s is not None else d[-1], alt if alt is not None else y[-1 if s is None else 0])
                for s, alt in DECK[uid]
            ]
            y = np.interp(station, *zip(*pairs))
        elif uid in portals:
            q = portals[uid]
            length = math.dist(*[enu.to_xz(*x) for x in q["coordinates"]])
            at_start = q["startDepthM"] > 0
            dist = station if at_start else d[-1] - station
            depth = max(q["startDepthM"], q["endDepthM"])
            if provisional:
                y -= np.clip(1 - dist / length, 0, 1) * depth
            else:
                # At the very end of a cutting, terrain and tunnel roof share a seam.
                # Sample just inside its sloping floor, never its top retaining edge.
                y[0 if at_start else -1] = (
                    float(np.interp(1, dist if at_start else dist[::-1], y if at_start else y[::-1]))
                    - depth / length
                )
        elif uid in TUNNELS:
            y -= 6.6 if uid in ("154155095", "415809227") else 6
        elif uid in ("154103671", "154103674"):
            distance = station if uid == "154103674" else d[-1] - station
            y += 5.58 * np.clip(distance / 120, 0, 1)
        elif uid == "154103638":
            y += 6.3 * (station / d[-1])
        elif uid == "154103633":
            # The second-level motorway link bridges both S4 carriageways.
            y += np.interp(
                station, [0, 86, 180, 350, d[-1] - 120, d[-1]], [6.3, 12.8, 12.8, 6.1, 6.1, 0]
            )
        elif uid in S4_BRIDGES:
            y = grade + 5.9
        elif uid in ("224315046", "606764863"):
            # Retain both mapped local underpasses below the motorway embankment.
            y = grade + 5.9
        elif uid in ("606764862", "415809222"):
            f = station if uid == "606764862" else d[-1] - station
            y += 5.58 * np.clip(1 - f / 160, 0, 1)
        elif br._bridge_way(w["tags"], True):
            y = grade + 5.8
        w.update(station=station, idx=np.searchsorted(station, d), xy=xy, y=y, grade=grade)
        weight = (
            7
            if uid in portals
            else 6
            if uid in DECK
            else 5
            if uid in PUBLIC
            else 4
            if uid not in TUNNELS
            else 1
        )
        for node, i in zip(w["node"], w["idx"]):
            samples[node].append((weight, y[i], uid, i))
    # Shared OSM nodes have a single, deterministic deck level.
    for node, members in samples.items():
        level = max(q[0] for q in members)
        ys = [q[1] for q in members if q[0] == level]
        height = max(ys)
        if level == 6 and max(ys) - min(ys) > 0.08:
            raise ValueError(f"Mismatched elevated node {node}: {members}")
        for _, _, key, i in members:
            net[key]["y"][i] = height
    for uid in TUNNELS:
        w = net[uid]
        s = w["station"]
        # Continue the cut beneath the taxiways. A chord between the two portals
        # would expose its soffit where the runway grading drops to 6.7 m.
        w["y"] = np.maximum(1.02, np.maximum(w["y"][0] - 0.068 * s, w["y"][-1] - 0.068 * (s[-1] - s)))
    return samples


def polyline(w):
    return np.column_stack((w["xy"][:, 0], w["y"], w["xy"][:, 1]))


def paths(net):
    out = []
    for name, keys in ROUTES.items():
        parts = node_path(net, keys)
        runs = []
        for uid, a, b in parts:
            w = net[uid]
            p = polyline(w)[w["idx"][a] : w["idx"][b] + 1]
            if not directions(w):
                raise ValueError(f"{uid} requires direction review")
            if runs and np.max(np.abs(p[0] - runs[-1][-1])) > 0.001:
                raise ValueError(f"gap at {uid}")
            runs.append(p if not runs else p[1:])
        xyz = np.vstack(runs)
        ds = np.linalg.norm(np.diff(xyz[:, [0, 2]], axis=0), axis=1)
        slope = float(np.max(np.abs(np.diff(xyz[:, 1])) / np.maximum(0.01, ds)))
        out.append(
            {
                "id": name,
                "oneway": True,
                "laneOffsetM": 0.0,
                "speedMps": 9.5 if "t4" in name else 11.0,
                "lengthM": round(sum(ds), 1),
                "maximumGrade": round(slope, 4),
                "wayIds": keys,
                "sections": [{"wayId": uid, "startIndex": a, "endIndex": b} for uid, a, b in parts],
                "pts": np.round(xyz, 3).tolist(),
            }
        )
    return out


def settle_grades(net):
    # Raise approaches to adjoining bridges over the actual drivable graph.
    # This is a maximum slope envelope, never a link to a crossing at another level.
    graph = defaultdict(list)
    heights = {}
    keys = {}
    for k, w in net.items():
        local = [(int(k), j) for j in range(len(w["station"]))]
        for n, j in zip(w["node"], w["idx"]):
            local[j] = (0, n)
        keys[k] = local
        for ref, y in zip(local, w["y"]):
            heights[ref] = max(float(y), heights.get(ref, -math.inf))
        for a, b, d in zip(local, local[1:], np.diff(w["station"])):
            graph[a].append((b, d))
            graph[b].append((a, d))
    queue = [(-v, k) for k, v in heights.items()]
    heapq.heapify(queue)
    while queue:
        neg, k = heapq.heappop(queue)
        if -neg < heights[k]:
            continue
        for m, ds in graph[k]:
            y = -neg - 0.095 * ds
            if y > heights[m] + 1.0e-6:
                heights[m] = y
                heapq.heappush(queue, (-y, m))
    for k, w in net.items():
        w["y"] = np.array([heights[n] for n in keys[k]])


def frame(w):
    p = polyline(w)
    diff = np.gradient(w["xy"], axis=0)
    n = np.column_stack((-diff[:, 1], np.zeros(len(diff)), diff[:, 0]))
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 0.0001)
    return p, n


def strip(mb, a, b, scale=0.05, up=False):
    m = len(a)
    verts = np.stack([a, b], axis=1).reshape(-1, 3)
    i = 2 * np.arange(m - 1, dtype="uint32")
    faces = np.column_stack((i, i + 2, i + 3, i, i + 3, i + 1)).reshape(-1, 3)
    v = verts[faces]
    normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    if up:
        flip = normal[:, 1] < 0
        faces[flip] = faces[flip][:, [0, 2, 1]]
    faces = faces[np.linalg.norm(normal, axis=1) > 1.0e-6]
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff((a + b) * 0.5, axis=0), axis=1))]
    uv = np.column_stack([np.tile([1.0, 0.0], m), np.repeat(d * scale, 2)])
    if len(faces):
        mb.add_mesh(verts, faces.ravel(), uv=uv)


def build_mesh(net, portals):
    surface = br.MeshBuilder("mat_asphalt_road_lanes", base_color=(0.93, 0.96, 1, 1))
    local = br.MeshBuilder("mat_concrete_architectural", base_color=(0.29, 0.31, 0.34, 1))
    wall = br.MeshBuilder(
        "mat_concrete_architectural", base_color=(0.7, 0.73, 0.77, 1), double_sided=True
    )
    road_shapes = {k: sh.LineString(w["xy"]).buffer(0.5 * w["width"] + 0.8) for k, w in net.items()}
    byid = list(net)
    tree = sh.STRtree(list(road_shapes.values()))
    posts = 0
    portal = {str(p["way"]): p for p in portals}
    for k, w in net.items():
        p, n = frame(w)
        wide = w["width"] * 0.5
        left, right = p - wide * n, p + wide * n
        main = w["tags"]["highway"] not in ("service", "residential", "unclassified")
        strip(surface if main else local, right, left, up=True)
        if k in DECK or k in S4_BRIDGES or k in ("154103633", "224315046", "606764863"):
            # Side fascias, slab soffit and outward parapets on elevated portions.
            depth = np.array([0, -0.63, 0])
            strip(wall, left + depth, right + depth)
            for edge in (left, right):
                strip(wall, edge + depth, edge + [0, 0.31, 0])
            # Place piers only at mapped carriageway clearances. Omit one wherever
            # another road occupies its footprint, including unconnected crossings.
            if k in ("1573934260", "232127420"):
                continue
            end = 0.0
            for i, point in enumerate(p):
                x, y, z = point
                if (
                    y - w["grade"][i] < 4.7
                    or w["station"][i] - end < 35
                    or w["station"][-1] - w["station"][i] < 8
                ):
                    continue
                if any(byid[j] != k for j in tree.query(sh.Point(x, z), predicate="intersects")):
                    continue
                base = w["grade"][i] - 2.6
                wall.add_cylinder(x, base, z, 0.72, 1.06, y - base - 0.44, segments=8, cap_top=False)
                posts += 1
                end = w["station"][i]
        if k in TUNNELS:
            rise = np.array([0.0, 5.22, 0.0])
            strip(wall, left, left + rise)
            strip(wall, right, right + rise)
            strip(wall, left + rise, right + rise)
        elif k in portal:
            a, b = portal[k]["startDepthM"], portal[k]["endDepthM"]
            length = math.dist(*[w["enu"].to_xz(*v) for v in portal[k]["coordinates"]])
            ds = w["station"] if a else w["station"][-1] - w["station"]
            top = np.clip(1 - ds / length, 0, 1) * max(a, b)
            ids = np.nonzero(ds <= length + 8)[0]
            for edge, side in ((left, -1), (right, 1)):
                crown = edge[ids] + np.column_stack(
                    [np.zeros(len(ids)), top[ids] + 0.32, np.zeros(len(ids))]
                )
                strip(wall, edge[ids] - [0, 0.35, 0], crown)
                strip(wall, crown, crown + side * n[ids] * 0.42)
    return [surface, local, wall], posts


def edges_and_nodes(net):
    hits = Counter(n for v in net.values() for n in v["node"])
    nodes = {}
    edges = []
    for uid, w in net.items():
        t = w["tags"]
        xyz = polyline(w)
        stops = [i for i, n in enumerate(w["node"]) if i == 0 or i == len(w["node"]) - 1 or hits[n] > 1]
        for i, j in list(itertools.pairwise(stops)):
            if w["node"][i] == w["node"][j] and j > i + 1:
                stops.append((i + j) // 2)
        stops.sort()
        for i, j in itertools.pairwise(stops):
            seg = xyz[w["idx"][i] : w["idx"][j] + 1]
            length = float(np.linalg.norm(np.diff(seg, axis=0), axis=1).sum())
            if length < 0.01:
                continue
            for k in (i, j):
                n = w["node"][k]
                pos = np.round(xyz[w["idx"][k]], 3).tolist()
                if n in nodes:
                    if nodes[n]["position"] != pos:
                        raise ValueError(f"Unmatched junction heights at {n}")
                    continue
                lon, lat = w["coords"][k]
                nodes[n] = {
                    "id": f"node/{n}",
                    "lonLat": [lon, lat],
                    "position": pos,
                    "boundary": not (CORE[0] < lon < CORE[2] and CORE[1] < lat < CORE[3])
                    and hits[n] == 1,
                }
            level = int(t.get("layer", 0))
            edges.append(
                {
                    "id": f"way/{uid}/{i}-{j}",
                    "osmWayId": int(uid),
                    "fromNode": nodes[w["node"][i]]["id"],
                    "toNode": nodes[w["node"][j]]["id"],
                    "pts": np.round(seg, 3).tolist(),
                    "lengthM": round(length, 3),
                    "widthM": w["width"],
                    "oneway": int(directions(w)),
                    "layer": level,
                    "bridge": br._bridge_way(t, True),
                    "tunnel": bool(t.get("tunnel")),
                    "name": t.get("name", ""),
                    "highway": t["highway"],
                    "access": t.get("access", "yes"),
                    "public": t.get("access", "yes") == "yes",
                    "surfaceVisible": not bool(t.get("tunnel")),
                }
            )
    return list(nodes.values()), edges


def network(net, paths):
    out = {}
    for uid, w in net.items():
        t = w["tags"]
        xyz = polyline(w)
        out[uid] = {
            "highway": t["highway"],
            "oneway": directions(w),
            "widthM": w["width"],
            **{
                k: t[k]
                for k in ("name", "bridge", "layer", "covered", "tunnel", "access", "service", "lanes")
                if k in t
            },
            "nodeIds": w["node"],
            "points": np.round(xyz[w["idx"]], 3).tolist(),
        }
    nodes, edges = edges_and_nodes(net)
    return {
        "schema": "theworld.road-network/v1",
        "nodes": nodes,
        "edges": edges,
        "origin": read(BASE / "manifest.json")["origin"],
        "crs": "EPSG:4326 and ENU-Y-UP metres",
        "stats": {
            "nodes": len(nodes),
            "edges": len(edges),
            "sourceWays": len(net),
            "renderedWays": len(net),
            "unrestrictedVehicleRoutes": len(paths),
        },
        "elevationModel": {
            "curbT4M": CURB_T4,
            "curbEastM": CURB_EAST,
            "maximumApproachGrade": 0.095,
            "method": "Shared OSM node heights, sampled finished ground, graded ramps and tunnel portals. Lane counts, road widths without explicit tags and deck elevations are visual estimates, not surveyed measurements.",
        },
        "sourceReferences": [
            "https://www.hzairport.cn/easygo/guide.html",
            "https://www.hzairport.com/notice/detail/id/32.html",
            "https://hznews.hangzhou.com.cn/chengshi/content/2019-04/28/content_7184593.htm",
        ],
        "schemaVersion": "theworld.airport-road-network/v1",
        "datum": "Regional ENU (+X east, +Y up, -Z north), metres",
        "source": URL,
        "sha256": HASH,
        "attribution": "© OpenStreetMap contributors, ODbL-1.0",
        "license": "https://www.openstreetmap.org/copyright",
        "ownership": "Junctions are shared OSM node IDs. Crossings in plan do not imply a connection. One-way edges follow stored node order. Dedicated airside and internal access are outside this graph.",
        "ways": out,
        "routes": [{k: v for k, v in r.items() if k != "pts"} for r in paths],
    }


def check(net, traffic):
    for r in traffic:
        assert r["maximumGrade"] <= 0.096 and r["oneway"]
        for k in r["wayIds"]:
            t = net[k]["tags"]
            assert t.get("access") not in ("private", "no") and not t.get("aeroway")
            assert directions(net[k])
    crossings = []
    for uid in DECK:
        w = net[uid]
        g = sh.LineString(w["xy"])
        for k, v in net.items():
            if k == uid:
                continue
            h = sh.LineString(v["xy"])
            for pt in sh.get_parts(g.intersection(h)):
                if pt.geom_type != "Point":
                    continue
                s, t = g.project(pt), h.project(pt)
                if abs(s - g.length) < 0.01 or abs(t - h.length) < 0.01 or min(s, t) < 0.01:
                    continue
                y = float(np.interp(s, w["station"], w["y"]) - np.interp(t, v["station"], v["y"]))
                if abs(y) < 0.005 and set(v["node"]) & set(w["node"]):
                    continue
                crossings.append({"upper": uid, "lower": k, "clearanceM": round(y - 0.63, 2)})
    return sorted(crossings, key=lambda c: c["clearanceM"])


def process(terrain, stage):
    from build_xiaoshan_airfield import TerrainSampler

    source = read(WORK / "source.json")
    if source["restrictions"]:
        raise ValueError("An updated OSM restriction requires route review")
    ground = TerrainSampler(terrain, "mid")
    enu = ground.enu
    portals = make_portals(source["ways"], enu)
    net = selected(source["ways"])
    for w in net.values():
        w["enu"] = enu
    samples = profiles(net, ground, enu, portals, False)
    settle_grades(net)
    traffic = paths(net)
    crossings = check(net, traffic)
    print("loop profiles", [(r["id"], r["lengthM"], r["maximumGrade"]) for r in traffic], flush=True)
    print("crossings", len(crossings), crossings[:5], flush=True)
    save(stage / "roads/network.json", network(net, traffic), True)
    old = read(BASE / "roads/ambient-paths.json")
    old["roads"] = [r for r in old["roads"] if r.get("id") not in ROUTES]
    xmin, zmax = enu.to_xz(*AREA[:2])
    xmax, zmin = enu.to_xz(*AREA[2:])
    keep = [
        r for r in old["roads"] if not any(xmin < x < xmax and zmin < z < zmax for x, y, z in r["pts"])
    ]
    old["roads"] = traffic + keep
    save(stage / "roads/ambient-paths.json", old, True)
    builders, posts = build_mesh(net, portals)
    with zipfile.ZipFile(RAW / "osm.zip") as z:
        rows = json.loads(z.read("xiaoshan/road.geojson"))["features"]
    carry = []
    retired = []
    box = sh.box(*CORE)
    for f in rows:
        t = f["properties"]
        uid = str(t["osm_id"])
        if (
            t.get("aeroway")
            or uid in net
            or (uid not in source["ways"] and sh.geometry.shape(f["geometry"]).intersects(box))
        ):
            retired.append(uid)
            continue
        carry.append(f)
    cfg = read(RAW / "region-config.json")
    m = read(BASE / "manifest.json")
    dem = br.RasterGrid(read(RAW / "dem.json"))
    lc = br.RasterGrid(read(RAW / "landcover.json"))
    water = br.compute_water_elevation_field(dem, lc)
    bare = br.compute_bare_ground(dem, lc, water)
    stats = br.build_roads_glb(
        stage / "roads/roads.glb",
        carry,
        dem,
        bare,
        enu,
        m["bounds"],
        cfg,
        water,
        extra_builders=builders,
        compact_vertex_colors=True,
    )
    print(stats, flush=True)
    save(
        stage / "qa.json",
        {
            "wayCount": len(net),
            "osmNodes": len(samples),
            "retired": len(retired),
            "posts": posts,
            "crossings": crossings,
            "stats": stats,
            "traffic": [{k: v for k, v in r.items() if k != "pts"} for r in traffic],
        },
    )
    if not (stats["bytes"] <= 9 * 1024 * 1024 and stats["triangles"] <= 160000):
        raise ValueError("Road budget exceeded")
    net_info = read(stage / "roads/network.json")
    digests = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted((stage / "roads").glob("*"))
        if f.is_file()
    }
    info = dict(
        **net_info["stats"],
        assetsSHA256=digests,
        osmSource=URL,
        osmSHA256=HASH,
        clearanceModel="Visual approximation only. Geometry follows mapped one-way roads. Numerical heights describe this model.",
        maximumRouteGrade=max(t["maximumGrade"] for t in traffic),
        minTerminalRoadClearanceM=crossings[0]["clearanceM"],
        referenceUrls=net_info["sourceReferences"],
    )
    save(
        stage / "manifest-patch.json",
        {
            "stats": {"bytes": {"roads": stats["bytes"]}, "triangles": {"roads": stats["triangles"]}},
            "layers": {"roadNetwork": "roads/network.json"},
            "airportRoadModel": info,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--portals-only", action="store_true", help="Write terrain inputs before meshing roads")
    parser.add_argument("--terrain", type=Path, default=BASE)
    parser.add_argument("--out", type=Path, default=WORK / "stage")
    opts = parser.parse_args()
    if opts.extract or not (WORK / "source.json").exists():
        extract()
    if opts.portals_only:
        o = read(BASE / "manifest.json")["origin"]
        make_portals(read(WORK / "source.json")["ways"], br.LocalENU(o["lon"], o["lat"]))
        raise SystemExit(0)
    process(opts.terrain, opts.out)
