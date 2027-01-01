#!/usr/bin/env python3
"""Export a metropolitan map to native transforms and two static 3D Tiles 1.1 sets.

Run after building metro.json. Default to Shanghai for existing callers. Example:
python3 pipeline/export_shanghai_metro.py --city-dir asia/china/chongqing/chongqing
Repeat --city-dir for multiple cities. Use --check for a read-only comparison
of all three descriptors and the source GLBs against their SHA-256 ledgers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
from functools import lru_cache
from itertools import product
from pathlib import Path

import numpy as np

from export_engine_package import (
    enu_to_ecef_matrix_col_major,
    local_z_up_child_matrix,
    wgs84_to_enu_meters,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CITY = ROOT / "asia/china/shanghai/shanghai"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def degree_lengths(origin):
    # Match createEnuProjection in sdk/theworld-three.mjs.
    d = wgs84_to_enu_meters(origin, origin["lon"] + 1, origin["lat"] + 1, 0)
    return d["eastM"], d["northM"]


def placement(city, source, landmark=None):
    """Project the GLB pivot directly into city ENU. The source frame scales its axes."""
    point = landmark or source
    pos = wgs84_to_enu_meters(city, point["lon"], point["lat"],
                              point.get("baseAltM" if landmark else "altM", 0))
    e, n, u = (pos[k] for k in ("eastM", "northM", "upM"))
    yaw, scale = point.get("yawDeg", 0), point.get("scale", 1)
    sx, sy = [round(a / b * scale, 12)
              for a, b in zip(degree_lengths(city), degree_lengths(source))]
    return {
        "threejs": {
            "positionM": [round(e, 3), round(u, 3), round(-n, 3)],
            "rotationYDeg": yaw, "scale": [sx, scale, sy],
        },
        "unity": {
            "positionM": [round(-e, 3), round(u, 3), round(-n, 3)],
            "worldEnuPositionM": [round(e, 3), round(u, 3), round(n, 3)],
            "rotationEulerDeg": [0, -yaw, 0], "scale": [sx, scale, sy],
        },
        "unreal": {
            "locationCm": [round(n * 100, 2), round(e * 100, 2), round(u * 100, 2)],
            "rotationPYRDeg": [0, -yaw, 0], "scale": [sy, sx, scale],
        },
    }


def native_export(city, city_dir=DEFAULT_CITY):
    out = city_dir / "metro"

    def uri(path):
        path = path.resolve(strict=True)
        path.relative_to(city_dir)
        return Path(os.path.relpath(path, out)).as_posix()

    anchor = city["origin"]
    context, districts, landmarks = [], [], []
    for tile in city["contextTiles"]:
        layers = tile["layers"]
        files = {k: {lod: uri(city_dir / layers[k][lod]) if layers[k].get(lod) else None for lod in ("low", "mid")}
                 for k in ("terrain", "buildings")}
        for k in ("water", "roads"):
            if layers.get(k):
                files[k] = uri(city_dir / layers[k])
        context.append({
            "id": tile["id"], "bounds": tile["bounds"], "wgs84Origin": tile["origin"],
            "baseLayers": files, **placement(anchor, tile["origin"]),
        })
    overrides = city.get("districtLayers", {})
    manifests = [(region, read(ROOT / region / 'manifest.json')) for region in city['districts']]
    manifests.extend((overlay['id'], overlay) for overlay in city.get('landmarkOverlays', []))
    for region, district in manifests:
        folder = ROOT / region
        folder.resolve().relative_to(city_dir)
        source, layers = district["origin"], district["layers"]
        override = overrides.get(region) or overrides.get(folder.name, {})
        variants = override.get("buildings", {})
        files = {"mid": uri(folder / (variants.get("mid") or layers["buildings"]["mid"]))}
        if "streaming" in city:
            # Use the district's matching ownership mask while high detail
            # loads. The complete city low tier never needs district meshes.
            low = variants.get("low") if variants else layers["buildings"].get("low")
            if low:
                files["low"] = uri(folder / low)
                geometry_bounds(out / files["low"])
        base_layers = {"buildings": files}
        for key in ("airfield", "airfieldNetwork", "siteSurface"):
            if reference := override.get(key) or layers.get(key):
                base_layers[key] = uri(folder / reference)
        for key in ("roads", "ambientPaths", "roadNetwork"):
            if reference := override.get(key):
                base_layers[key] = uri(folder / reference)
        districts.append({
            "id": region, "bounds": district["bounds"], "wgs84Origin": source,
            "baseLayers": base_layers,
            **({'sourceKind': 'in-progress-city-landmark-overlay', 'refinement': district['refinement']}
               if district.get('schemaVersion') == 'theworld.landmark-overlay/v1' else {}),
            **placement(anchor, source),
        })
        for lm in read(folder / layers["landmarks"])["landmarks"]:
            landmark = {
                "id": lm["id"], "districtId": region, "file": uri(folder / lm["file"]),
                "name": lm["name"], "nameEn": lm.get("nameEn", lm["name"]),
                "wgs84": {"lon": lm["lon"], "lat": lm["lat"], "baseAltM": lm.get("baseAltM", 0)},
                **placement(anchor, source, lm),
            }
            if city.get("tallBuildingInventory") or district.get('refinement', {}).get('tallBuildingInventory'):
                for key in ("category", "countsTowardBuildingCoverage", "tallBuildingRank", "towerPartId", "sharedPodiumId"):
                    if key in lm:
                        landmark[key] = lm[key]
            landmarks.append(landmark)
    if len(landmarks) != city["stats"]["landmarksCount"]:
        raise ValueError("Landmark registry totals changed. Rebuild metro.json first.")
    native = {
        "schemaVersion": "theworld.metro-engine-export/v1", "regionId": city["id"],
        "buildId": city["buildId"], "name": city["name"], "nameEn": city["nameEn"],
        "wgs84Origin": anchor, "bounds": city["bounds"], "waterLevelM": city["waterLevelM"],
        "ogc3DTileset": "tileset.json", "ogc3DTilesetLow": "tileset-low.json",
        "coordinateConventions": {
            "sourceGlb": "Right-handed glTF meters (+X East, +Y Up, -Z North).",
            "unity": "Left-handed glTFast meters (-X East, +Y Up, -Z North).",
            "unreal": "Left-handed UE5 centimeters (+X North, +Y East, +Z Up).",
            "placement": "All positions are relative to the city origin. Apply translation and "
                         "axis scale on the parent, then rotate its child GLB locally (T S R). "
                         "Landmark positions already include the district offset.",
            "verticalDatum": city["coordinateSystem"]["verticalDatum"],
            "ecef": "One tangent plane at the city origin. Origin altitude used directly, "
                    "without a geoid correction or Earth curvature within the scene.",
        },
        "loadPolicy": {
            "selection": "Choose one complete tier. All file paths resolve from this directory.",
            "low": "Context terrain.low, water and buildings.low across the entire city.",
            "high": "Context terrain.mid, water, roads and buildings.mid outside district cores, "
                    "plus all districtLayers buildings.mid and all landmarks.",
        },
        "contextTiles": context, "districtLayers": districts, "landmarks": landmarks,
        "provenance": uri(city_dir / city["provenance"]), "license": city["license"],
        "attribution": city["attribution"],
    }
    if "streaming" in city:
        native["streaming"] = city["streaming"]
        native["loadPolicy"]["streaming"] = (
            "For native high-tier streaming, a district's buildings.low may stand in while "
            "its buildings.mid and landmarks load. Swap them together. Both static tilesets "
            "contain complete tiers without temporary district meshes."
        )
    if "riverProfiles" in city:
        native["riverProfiles"] = uri(city_dir / city["riverProfiles"])
    if "tallBuildingInventory" in city:
        native["tallBuildingInventory"] = uri(city_dir / city["tallBuildingInventory"])
        inventory = read(city_dir / city["tallBuildingInventory"])
        ranks = [lm["tallBuildingRank"] for lm in landmarks if "tallBuildingRank" in lm]
        if len(ranks) != inventory["count"] or set(ranks) != {t["rank"] for t in inventory["buildings"]}:
            raise ValueError("Native export does not include each independently verified tall building")
    if "tallBuildingLevelReview" in city:
        native["tallBuildingLevelReview"] = uri(city_dir / city["tallBuildingLevelReview"])
    # Preserve the original flat-water descriptor exactly. For a river with
    # a gradient expose the actual absolute surface heights of every GLB.
    wet = []
    for tile in context:
        if water := tile["baseLayers"].get("water"):
            alt = tile["wgs84Origin"].get("altM", 0)
            limits = [round(float(v[2]) + alt, 4) for v in geometry_bounds(out / water)]
            wet.append((tile, limits))
    if any(abs(z - city["waterLevelM"]) > 0.001 for _, pair in wet for z in pair):
        for tile, pair in wet:
            tile["waterElevationRangeM"] = pair
        native["coordinateConventions"]["water"] = (
            "waterLevelM is a reflection reference. Preserve each GLB's river gradient and "
            "individual lake elevations. Per-tile waterElevationRangeM is absolute in the vertical datum."
        )
    return native


def contents(native, tier):
    """Mirror the SDK's handoff between full low and cut-out high buildings."""
    lod = "low" if tier == "low" else "mid"
    for tile in native["contextTiles"]:
        layers = tile["baseLayers"]
        yield layers["terrain"][lod], tile
        if "water" in layers:
            yield layers["water"], tile
        if tier == "high" and "roads" in layers:
            yield layers["roads"], tile
        if layers["buildings"].get(lod):
            yield layers["buildings"][lod], tile
    for district in native["districtLayers"]:
        layers = district["baseLayers"]
        if "airfield" in layers:
            yield layers["airfield"], district
        if "siteSurface" in layers:
            yield layers["siteSurface"], district
        if tier == "high":
            if "roads" in layers:
                yield layers["roads"], district
            yield layers["buildings"]["mid"], district
    if tier == "high":
        for lm in native["landmarks"]:
            yield lm["file"], lm


@lru_cache(maxsize=None)
def geometry_bounds(path):
    """Measure the pipeline's static GLBs in 3D Tiles local Z-up (+X, -Z, +Y)."""
    data = path.read_bytes()
    magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError(f"Invalid GLB header: {path}")
    doc = json.loads(data[20:20 + size])
    start = 28 + size
    if data[start-4:start] != b"BIN\0" or any(
        set(n) & {"matrix", "rotation", "scale", "translation", "extensions"} for n in doc["nodes"]
    ):
        raise ValueError(f"Expected static geometry baked in GLB coordinates: {path}")
    for image in doc.get("images", []):
        if "uri" in image:
            (path.parent / image["uri"]).resolve(strict=True).relative_to(ROOT / "materials")
    bounds = []
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            a = doc["accessors"][primitive["attributes"]["POSITION"]]
            view = doc["bufferViews"][a["bufferView"]]
            if (a["type"], a["componentType"], view["buffer"]) != ("VEC3", 5126, 0):
                raise ValueError(f"Expected float positions in {path}")
            points = np.ndarray((a["count"], 3), dtype="<f4", buffer=data,
                                offset=start + view.get("byteOffset", 0) + a.get("byteOffset", 0),
                                strides=(view.get("byteStride", 12), 4))
            limits = np.array([points.min(axis=0), points.max(axis=0)], dtype=float)
            if not np.isfinite(limits).all() or not np.allclose(limits, [a["min"], a["max"]]):
                raise ValueError(f"Position accessor bounds mismatch in {path}")
            bounds.extend(limits[:, [0, 2, 1]] * [1, -1, 1])
    return np.min(bounds, axis=0), np.max(bounds, axis=0)


def box(lo, hi, padding):
    center = (hi + lo) / 2
    half_axes = np.diag((hi - lo) / 2 + padding)
    return {"box": np.round(np.r_[center, half_axes.ravel()], 5).tolist()}


def tile_matrix(entry):
    """Compose translation × city projection × yaw. Check all native axis conversions."""
    three, unity, ue = entry["threejs"], entry["unity"], entry["unreal"]
    e, u, south = three["positionM"]
    n, yaw = -south, three["rotationYDeg"]
    sx, sz, sy = three["scale"]
    if (unity["positionM"] != [-e, u, -n] or unity["worldEnuPositionM"] != [e, u, n]
            or not np.allclose(ue["locationCm"], np.array([n, e, u]) * 100, rtol=0, atol=0.051)
            or unity["rotationEulerDeg"] != [0, -yaw, 0] or ue["rotationPYRDeg"] != [0, -yaw, 0]
            or unity["scale"] != [sx, sz, sy] or ue["scale"] != [sy, sx, sz]):
        raise ValueError(f"Native transforms disagree for {entry['id']}")
    matrix = np.reshape(local_z_up_child_matrix(e, n, u, yaw), (4, 4), order="F")
    matrix[:3, :3] = np.diag([sx, sy, sz]) @ matrix[:3, :3]
    if not np.isfinite(matrix).all() or np.linalg.det(matrix) <= 0:
        raise ValueError(f"Invalid transform for {entry['id']}")
    return matrix


def tileset(native, tier, city_dir=DEFAULT_CITY):
    origin = native["wgs84Origin"]
    ecef = enu_to_ecef_matrix_col_major(origin["lon"], origin["lat"], origin.get("altM", 0))
    children, corners, seen = [], [], set()
    for file, entry in contents(native, tier):
        if file in seen:
            raise ValueError(f"Duplicate content in {tier}: {file}")
        seen.add(file)
        transform = tile_matrix(entry)
        volume = box(*geometry_bounds(city_dir / "metro" / file), 0.1)
        children.append({
            "boundingVolume": volume, "transform": transform.ravel(order="F").tolist(),
            "geometricError": 0, "content": {"uri": file},
        })
        # Bound all eight corners, including roofs and complete cross-border footprints.
        b = np.asarray(volume["box"])
        xyz = b[:3] + np.array(list(product((-1, 1), repeat=3))) @ b[3:].reshape(3, 3)
        corners.extend(xyz @ transform[:3, :3].T + transform[:3, 3])
    root = box(np.min(corners, axis=0), np.max(corners, axis=0), 1)
    center, half = np.array(root["box"][:3]), np.array(root["box"][3::4])
    if not (np.abs(corners - center) <= half).all():
        raise ValueError(f"Child outside parent volume in {tier}")
    return {
        "asset": {"version": "1.1", "generator": f"TheWorld {city_dir.name.title()} Metro",
                  "tilesetVersion": native["buildId"]},
        "geometricError": 1200,
        "root": {
            "boundingVolume": root, "geometricError": 480, "refine": "ADD",
            "transform": ecef, "children": children,
        },
    }


def check_signatures(city_dir, native):
    """Match all referenced models against the city and per-district ledgers."""
    out = city_dir / "metro"
    ledger = read(out / native["provenance"])
    if "riverProfiles" in native:
        profile = out / native["riverProfiles"]
        if hashlib.sha256(profile.read_bytes()).hexdigest() != ledger["riverProfilesSHA256"]:
            raise ValueError(f"River profile signature mismatch: {profile}")
    if "tallBuildingInventory" in native:
        inventory = out / native["tallBuildingInventory"]
        if hashlib.sha256(inventory.read_bytes()).hexdigest() != ledger["tallBuildingInventory"]["sha256"]:
            raise ValueError(f"Tall building inventory signature mismatch: {inventory}")
    if "tallBuildingLevelReview" in native:
        review = out / native["tallBuildingLevelReview"]
        if hashlib.sha256(review.read_bytes()).hexdigest() != ledger["tallBuildingLevelReview"]["sha256"]:
            raise ValueError(f"Level-only building review signature mismatch: {review}")
    city_records = ledger["artifacts"]
    records = {(city_dir / uri).resolve(): obj for uri, obj in city_records.items()}
    for district in native["districtLayers"]:
        folder = ROOT / district["id"]
        index = read(folder / "building/index.json")
        for item in index["landmarks"]:
            records[folder / item["glbFile"]] = item
        for batch in index["batches"]:
            for item in read(folder / batch["recordFile"])["artifacts"].values():
                records[folder / item["file"]] = item
    files = {(out / uri).resolve() for tier in ("low", "high") for uri, _ in contents(native, tier)}
    for district in native["districtLayers"]:
        if low := district["baseLayers"]["buildings"].get("low"):
            files.add((out / low).resolve())
    for path in files:
        if path not in records:
            raise ValueError(f"Missing provenance record: {path}")
        record = records[path]
        if (path.stat().st_size != record["bytes"] or
                hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]):
            raise ValueError(f"GLB signature mismatch: {path}")
    print(f"{city_dir.name}: verified {len(files)} GLB signatures")


def export_metro(city_dir=DEFAULT_CITY, *, check=False):
    city_dir = Path(city_dir).resolve(strict=True)
    geometry_bounds.cache_clear()
    city = read(city_dir / "metro.json")
    if city_dir != (ROOT / city["id"]).resolve():
        raise ValueError(f"City manifest path disagrees with id: {city_dir}")
    native = native_export(city, city_dir)
    exports = {
        "engine-manifest.json": native,
        native["ogc3DTileset"]: tileset(native, "high", city_dir),
        native["ogc3DTilesetLow"]: tileset(native, "low", city_dir),
    }
    if check:
        check_signatures(city_dir, native)
    for name, doc in exports.items():
        path = city_dir / "metro" / name
        body = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if check:
            if path.read_text(encoding="utf-8") != body:
                raise ValueError(f"Outdated export: {path}")
        else:
            path.write_text(body, encoding="utf-8")
        count = (f"{len(doc['root']['children'])} GLBs" if "root" in doc
                 else f"{len(native['landmarks'])} landmarks")
        print(f"{path.relative_to(ROOT)} ({count})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city-dir", type=Path, action="append", help="City folder containing metro.json")
    parser.add_argument("--check", action="store_true", help="Check all assets and compare with existing exports.")
    args = parser.parse_args()
    for city_dir in args.city_dir or [DEFAULT_CITY]:
        export_metro(city_dir, check=args.check)
