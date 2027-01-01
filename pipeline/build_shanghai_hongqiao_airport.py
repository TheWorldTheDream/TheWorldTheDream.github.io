#!/usr/bin/env python3
"""Compile the mapped Hongqiao airport and west transport hub functional site."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from build_region import RasterGrid
from install_hongqiao_transport import install as install_transport

ROOT = Path(__file__).resolve().parents[1]
REGION_ID = "asia/china/shanghai/shanghai/hongqiao-airport"
REGION = ROOT / REGION_ID
RAW = ROOT / "raw-sources/shanghai/hongqiao-airport"
BOUNDS = [121.3125, 31.174, 121.349, 31.221]
ORIGIN = {"lon": 121.33075, "lat": 31.1975, "altM": 0.0}
REFS = REGION / "building/references"
REGISTRY = REGION / "landmarks/registry.json"

OFFICIAL_FBO = "https://www.shanghaiairport.com/gwhk/index.html"
HISTORIC_AERIAL = "https://commons.wikimedia.org/wiki/File:Shanghai_Hongqiao_2024_%28cropped%29.jpg"
BUS_PHOTO = "https://commons.wikimedia.org/wiki/File:Minhang-Hongqiao_Bus_Line_2_at_Honhqiao_West_Transport_Hub_in_Shanghai%2C_China_20251122.jpg"
TERMINAL_PHOTO = "https://commons.wikimedia.org/wiki/File:B-2486_at_Hongqiao_Airport_T2.jpg"


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def spawn(ground):
    def point(name, lon, lat, alt_m, heading, pitch, end=None, distance=None):
        value = {"name": name, "lon": lon, "lat": lat, "altM": round(ground.sample(lon, lat) + alt_m, 2),
                 "headingDeg": heading, "pitchDeg": pitch}
        if end is not None:
            x, y = end
            value.update(endLon=x, endLat=y, endAltM=round(ground.sample(x, y) + alt_m, 2))
        if distance is not None:
            value["distanceM"] = distance
        return value
    return {
        "overview": point("虹桥枢纽与双跑道全景", 121.33075, 31.1775, 1700, 0, -34, distance=3600),
        "drone": point("航站楼与东侧停机坪上空", 121.3378, 31.1954, 85, 270, -13,
                       end=(121.3262, 31.1964)),
        "drive": {"name": "虹桥路 · T1 高架进场", "lon": 121.3421962, "lat": 31.19582905,
                  "altM": 12.516, "headingDeg": 166, "pitchDeg": 2, "endLon": 121.3424291,
                  "endLat": 31.195032, "endAltM": 12.664},
        "walk": point("虹桥站西侧 · 申贵路", 121.313825, 31.1965539, 1.65, 355, 2,
                      end=(121.313795, 31.196864)),
    }


def build_config(inventory, ground):
    dem = read(RAW / "raster/dem.json")
    landcover = read(RAW / "raster/landcover.json")
    return {
        "schemaVersion": "theworld.region/v1",
        "id": REGION_ID,
        "adcode": "310100",
        "name": "上海虹桥国际机场与虹桥交通枢纽",
        "nameEn": "Shanghai Hongqiao International Airport and Transport Hub",
        "description": "跨长宁区与闵行区的交通功能区。以真实机场、铁路、交通运输及停车设施地块划界；周边城区由上海都市背景连续覆盖。",
        "coordinateSystem": {"frame": "ENU-Y-UP", "units": "meters", "crs": "EPSG:4326",
                             "verticalDatum": "EGM2008 orthometric"},
        "origin": ORIGIN,
        "bounds": BOUNDS,
        "minimumBuildingAreaM2": 0.1,
        "waterLevelM": 0.0,
        "maxShipOffsetM": 0.0,
        "spawnPoints": spawn(ground),
        "lighting": {"glassGain": 0.13, "facadeGain": 0.45, "roadGain": 0.2},
        "attribution": [
            {"name": "© OpenStreetMap contributors", "license": "ODbL-1.0",
             "url": "https://www.openstreetmap.org/copyright", "source": inventory["sourceUrl"],
             "sha256": inventory["sourcePbfSha256"],
             "notes": "Shanghai snapshot " + inventory["sourceSnapshot"] +
                      ". Aerodrome, rail precincts, full footprints, paved surfaces, waterways and transport network."},
            dem["attribution"], landcover["attribution"],
            {"name": "TheWorld Contributors", "license": "CC-BY-4.0",
             "url": "https://github.com/TheWorldTheDream/TheWorldTheDream.github.io",
             "notes": "Original geometry and materials; runway grading estimated from the source DSM. Reference photos are linked, with no image redistribution."}
        ],
    }


def build_styles(inventory, landmarks):
    # GLO-30 DSM residuals are spatially coarse and may predate structures.
    # Sizes here are intentionally conservative estimates for unidentified services.
    terminal = ("civic_arena_hub", "mat_glass_curtain_sky", True)
    garage = ("commercial_mall", "mat_facade_office_stone", True)
    hangar = ("industrial_depot", "mat_facade_industrial_metal", False)
    utility = ("industrial_depot", "mat_facade_industrial_metal", True)
    office = ("academic_campus", "mat_facade_office_stone", True)
    types = {
        70364443: (*terminal, 38.2, "DSM p95 38.2 m over terrain.", HISTORIC_AERIAL),
        71898265: (*garage, 13.3, "DSM p80 13.3 m over terrain.", HISTORIC_AERIAL),
        93184730: (*terminal, 14.2, "DSM p95 14.2 m over terrain.", HISTORIC_AERIAL),
        327473856: (*hangar, 12., "Hangar type, estimated eaves; older DSM misses most of roof.", HISTORIC_AERIAL),
        327473860: (*hangar, 9., "Hangar type, estimated eaves; older DSM misses much of roof.", HISTORIC_AERIAL),
        327613444: (*hangar, 12.5, "Mapped airline hangar, estimated eaves; DSM does not resolve roof.", HISTORIC_AERIAL),
        328013621: (*hangar, 8.7, "DSM p80 8.7 m over terrain, coarse estimate.", HISTORIC_AERIAL),
        364714567: (*utility, 5., "Unclassified low service building; height estimated.", HISTORIC_AERIAL),
        392964430: (*terminal, 8., "Transport building, coarse service-level estimate.", BUS_PHOTO),
        449054625: (*terminal, 27.3, "DSM p80 27.3 m over terrain.", HISTORIC_AERIAL),
        469610729: (*utility, 4., "Unclassified service building; estimated.", HISTORIC_AERIAL),
        469610761: (*utility, 3., "23.54 m² small mapped independent service structure; estimated.", HISTORIC_AERIAL),
        469610770: (*office, 7.5, "Mapped business aviation terminal; DSM p80 7.4 m, rounded.", OFFICIAL_FBO),
        469610771: (*hangar, 10., "Adjacent FBO hangar type, estimated eaves. Operator reports two hangars totaling 10,000 m².", OFFICIAL_FBO),
        469610773: (*utility, 3.8, "Unclassified low service building; height estimated.", HISTORIC_AERIAL),
        861029093: (*utility, 6., "Airside service structure; height estimated.", HISTORIC_AERIAL),
        1424529865: (*utility, 4., "Unclassified service building; height estimated.", HISTORIC_AERIAL),
        1443258835: (*office, 5., "Mapped VVIP terminal annex; height estimated.", HISTORIC_AERIAL),
        1576039969: (*utility, 6., "Airside service structure; height estimated.", HISTORIC_AERIAL),
        1576040005: (*utility, 6., "Mapped industrial ancillary structure; estimated height.", HISTORIC_AERIAL),
        21913345: (*terminal, 23.2, "DSM p95 23.2 m over terrain.", TERMINAL_PHOTO),
    }
    hero_by_osm = {
        str(osm_id).split("/")[-1]: hero
        for hero in landmarks
        for osm_id in hero.get("replacesOsmIds", [])
    }
    overrides = {}
    for row in inventory["candidates"]:
        osm_id = row["osmId"]
        hero = hero_by_osm.get(str(osm_id))
        field = types.get(osm_id)
        if field is None:
            field = (*utility, 5., "Mapped transport service building; unverified estimated height.", HISTORIC_AERIAL)
        archetype, facade, flat, height, reason, url = field
        evidence_kind = "dsm-estimate" if "DSM p" in reason else "typology-estimate"
        if hero:
            evidence_kind = "registered-model"
            # LoD1 still depicts each original footprint, while LoD2 is cut out.
            height = hero["heightM"]
            reason = "LoD3 companion registry and architectural dossier; see building/" + hero["id"] + ".json"
        overrides[str(osm_id)] = {
            "osmId": str(osm_id), "name": row["tags"].get("name", ""),
            "archetype": archetype, "facadeMaterial": facade,
            "roofShape": "flat" if flat else "low_gable_metal",
            "roofMaterial": "mat_concrete_architectural",
            "simpleSlab": flat, "includeAboveGround": True,
            "heightM": height, "heightSource": reason, "heightEvidenceKind": evidence_kind, "reference": url,
            "rationale": reason + " Roof/facade use airport-appropriate visual archetypes. Background estimates do not imply photo-verified individual geometry."
        }
    write(REFS / "style-overrides.json", {
        "schemaVersion": "theworld.building-style-overrides/v1", "regionId": REGION_ID,
        "summary": {"totalOverrides": len(overrides),
                    "byArchetype": dict(Counter(v["archetype"] for v in overrides.values()))},
        "overrides": overrides,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-patch", action="append", type=Path, default=[])
    parser.add_argument("--transport-output", type=Path, default=RAW / "transport-output")
    args = parser.parse_args()
    inventory = read(RAW / "footprint-inventory.json")
    ground = RasterGrid(read(RAW / "raster/ground-airfield.json"))
    entries = {v["id"]: v for v in read(REGISTRY).get("landmarks", [])} if REGISTRY.exists() else {}
    for patch in args.registry_patch:
        data = read(patch)
        if isinstance(data, dict):
            rows = data.get("landmarks", [data])
        else:
            rows = data
        for item in rows:
            entries[item["id"]] = item
    write(REGISTRY, {"schemaVersion": "theworld.landmarks/v1", "regionId": REGION_ID,
                     "landmarks": list(entries.values())})
    build_styles(inventory, entries.values())
    config = build_config(inventory, ground)
    write(REGION / "manifest.json", config)
    subprocess.run([
        sys.executable, str(ROOT / "pipeline/build_region.py"), "--region-dir", str(REGION),
        "--osm-zip", str(RAW / "osm/hongqiao-airport.zip"),
        "--dem-json", str(RAW / "raster/dem.json"),
        "--ground-json", str(RAW / "raster/ground-airfield.json"),
        "--landcover-json", str(RAW / "raster/landcover.json"),
    ], cwd=ROOT, check=True)
    manifest = read(REGION / "manifest.json")
    manifest["functionalSite"] = {
        "kind": "airport-rail-transport-hub",
        "withinAdministrativeAdcodes": ["310105", "310112"],
        "boundary": "building/references/functional-site.geojson",
        "footprintInventory": "building/references/footprint-inventory.json",
        "independentBuildings": inventory["functionalSiteCount"],
        "rectangleBuildings": inventory["rectangleEligibleCount"],
        "otherContextBuildings": inventory["contextCount"],
    }
    if manifest["stats"]["buildingsCount"] != inventory["functionalSiteCount"]:
        raise ValueError("Compiler count differs from independent mapped functional-site buildings")
    # The compiler's reference counter includes all explicit overrides. Record
    # sources more precisely, including estimates and dossier-backed models.
    overrides = read(REFS / "style-overrides.json")["overrides"]
    manifest["stats"]["heightEvidence"] = dict(Counter(
        v["heightEvidenceKind"] for v in overrides.values()))
    write(REGION / "manifest.json", manifest)
    # Keep actual water geometry but disable vessel paths in drainage channels.
    ambient_file = REGION / "roads/ambient-paths.json"
    ambient = read(ambient_file)
    ambient["riverPath"] = []
    write(ambient_file, ambient)
    install_transport(REGION, args.transport_output)
    # The shared compiler hashed its preliminary road mesh. Recalculate the
    # cache version using the installed transport layers and final registry.
    digest = hashlib.sha256()
    for path in sorted(REGION.glob("*/*.glb")):
        digest.update(path.read_bytes())
    for path in (REGISTRY, ambient_file, REGION / "roads/network.json",
                 REGION / "airfield/network.json", REGION / "airfield/grade.json"):
        digest.update(path.read_bytes())
    manifest = read(REGION / "manifest.json")
    manifest["buildId"] = "v5-" + digest.hexdigest()[:12]
    write(REGION / "manifest.json", manifest)


if __name__ == "__main__":
    main()
