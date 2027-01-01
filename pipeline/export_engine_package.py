#!/usr/bin/env python3
"""Cross-Engine Exporter for Unreal Engine 5, Unity, and OGC 3D Tiles 1.1.

For any administrative region directory (e.g. `asia/china/zhejiang/hangzhou/xiaoshan`),
this zero-token script generates:
  1. `tileset.json`         — Standard OGC 3D Tiles 1.1 tileset with exact WGS84 ECEF
                              matrices so **Cesium for Unreal**, **Cesium for Unity**, and
                              **CesiumJS** can stream the region straight from GitHub Pages!
  2. `engine-manifest.json` — Pre-computed native transforms for **Unity (Left-Handed Y-Up m)**
                              and **Unreal Engine 5 (Left-Handed Z-Up cm)** for every layer
                              and every LoD3 landmark, plus optional `.zip` packaging.
"""

from __future__ import annotations

import argparse
import json
import math
import zipfile
from pathlib import Path
from typing import Dict, List

RAD = math.pi / 180.0
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)


def enu_to_ecef_matrix_col_major(lon_deg: float, lat_deg: float, h_m: float = 0.0) -> List[float]:
    """Compute column-major 4x4 ENU (+X East, +Y North, +Z Up) -> WGS84 ECEF matrix for OGC 3D Tiles 1.1."""
    lon = lon_deg * RAD
    lat = lat_deg * RAD
    slon, clon = math.sin(lon), math.cos(lon)
    slat, clat = math.sin(lat), math.cos(lat)

    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * slat * slat)
    x0 = (n + h_m) * clat * clon
    y0 = (n + h_m) * clat * slon
    z0 = (n * (1.0 - WGS84_E2) + h_m) * slat

    east = (-slon, clon, 0.0)
    north = (-slat * clon, -slat * slon, clat)
    up = (clat * clon, clat * slon, slat)

    return [
        round(east[0], 10), round(east[1], 10), round(east[2], 10), 0.0,
        round(north[0], 10), round(north[1], 10), round(north[2], 10), 0.0,
        round(up[0], 10), round(up[1], 10), round(up[2], 10), 0.0,
        round(x0, 4), round(y0, 4), round(z0, 4), 1.0,
    ]


def local_z_up_child_matrix(east_m: float, north_m: float, up_m: float, yaw_deg: float = 0.0, scale: float = 1.0) -> List[float]:
    """Child transform in 3D Tiles Z-up ENU parent frame corresponding to Three.js rotation.y = yaw_deg."""
    # In Three.js Y-up (+X East, +Y Up, +Z South):
    #   x' =  cos(yaw)*x + sin(yaw)*z
    #   z' = -sin(yaw)*x + cos(yaw)*z
    # Under 3D Tiles 1.1 glTF Y-up -> Z-up (X_t = x, Y_t = -z, Z_t = y):
    #   X_t' = cos(yaw)*X_t - sin(yaw)*Y_t
    #   Y_t' = sin(yaw)*X_t + cos(yaw)*Y_t
    a = yaw_deg * RAD
    c, s = math.cos(a) * scale, math.sin(a) * scale
    return [
        round(c, 8), round(s, 8), 0.0, 0.0,
        round(-s, 8), round(c, 8), 0.0, 0.0,
        0.0, 0.0, round(scale, 8), 0.0,
        round(east_m, 3), round(north_m, 3), round(up_m, 3), 1.0,
    ]


def wgs84_to_enu_meters(origin: dict, lon: float, lat: float, alt_m: float) -> Dict[str, float]:
    lat_r = float(origin["lat"]) * RAD
    m_per_lat = 111132.92 - 559.82 * math.cos(2 * lat_r) + 1.175 * math.cos(4 * lat_r)
    m_per_lon = 111412.84 * math.cos(lat_r) - 93.5 * math.cos(3 * lat_r)
    east = (lon - float(origin["lon"])) * m_per_lon
    north = (lat - float(origin["lat"])) * m_per_lat
    up = alt_m - float(origin.get("altM", 0.0))
    return {"eastM": east, "northM": north, "upM": up}


def export_region(region_dir: Path, bundle_zip: Path | None = None) -> None:
    region_dir = region_dir.resolve()
    manifest_path = region_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest.json in {region_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    origin = manifest["origin"]
    w, s, e, n = manifest["bounds"]
    # Parent volumes must contain the full HLOD, including supertall crowns.
    stats = manifest.get("stats", {})
    ground_max = stats.get("elevationRangeM", [0, 0])[1]
    min_h, max_h = -30.0, max(420.0, ground_max + stats.get("maxBuildingHeightM", 0) + 30.0)
    region_rad = [
        round(w * RAD, 9),
        round(s * RAD, 9),
        round(e * RAD, 9),
        round(n * RAD, 9),
        min_h,
        max_h,
    ]

    landmarks_list = []
    lm_rel = manifest.get("layers", {}).get("landmarks")
    if lm_rel and (region_dir / lm_rel).exists():
        reg = json.loads((region_dir / lm_rel).read_text(encoding="utf-8"))
        landmarks_list = reg.get("landmarks", [])

    def landmark_top(lm):
        return lm.get("baseAltM", 0) + lm.get("heightM", 120) * lm.get("scale", 1) + 30.0

    def landmark_region(lm):
        radius_m = max(float(lm.get("cutoutRadiusM", 100.0)), float(lm.get("extentRadiusM", 0.0)))
        r_deg = max(0.0012, radius_m / 90000.0)
        return [
            round((float(lm["lon"]) - r_deg) * RAD, 9),
            round((float(lm["lat"]) - r_deg) * RAD, 9),
            round((float(lm["lon"]) + r_deg) * RAD, 9),
            round((float(lm["lat"]) + r_deg) * RAD, 9),
            min(-20.0, float(lm.get("baseAltM", 0.0)) - 5.0),
            landmark_top(lm),
        ]

    for lm in landmarks_list:
        volume = landmark_region(lm)
        region_rad = [min(region_rad[i], volume[i]) if i in (0, 1, 4) else max(region_rad[i], volume[i])
                      for i in range(6)]

    # -----------------------------------------------------------------------
    # 1. Build OGC 3D Tiles 1.1 `tileset.json` (for Cesium for Unreal & Unity)
    # -----------------------------------------------------------------------
    layers = manifest.get("layers", {})
    tile_children = []

    for uri, err in [
        (layers.get("terrain", {}).get("mid") or layers.get("terrain", {}).get("low"), 240.0),
        (layers.get("water"), 180.0),
        (layers.get("roads"), 140.0),
        (layers.get("airfield"), 140.0),
    ]:
        if uri and (region_dir / uri).exists():
            tile_children.append(
                {
                    "boundingVolume": {"region": region_rad},
                    "geometricError": 0.0,
                    "refine": "ADD",
                    "content": {"uri": uri},
                }
            )

    # Hierarchical HLOD for buildings: Coarse LOD1 refines (REPLACE) into Detailed LOD2 + Hero LOD3 Landmarks!
    fine_children = []
    if layers.get("buildings", {}).get("mid"):
        fine_children.append(
            {
                "boundingVolume": {"region": region_rad},
                "geometricError": 0.0,
                "content": {"uri": layers["buildings"]["mid"]},
            }
        )

    for lm in landmarks_list:
        enu = wgs84_to_enu_meters(origin, float(lm["lon"]), float(lm["lat"]), float(lm.get("baseAltM", 0.0)))
        lm_region = landmark_region(lm)
        fine_children.append(
            {
                "boundingVolume": {"region": lm_region},
                "geometricError": 0.0,
                "transform": local_z_up_child_matrix(
                    enu["eastM"],
                    enu["northM"],
                    enu["upM"],
                    yaw_deg=float(lm.get("yawDeg", 0.0)),
                    scale=float(lm.get("scale", 1.0)),
                ),
                "content": {"uri": lm["file"]},
            }
        )

    if layers.get("buildings", {}).get("low"):
        tile_children.append(
            {
                "boundingVolume": {"region": region_rad},
                "geometricError": 95.0,
                "refine": "REPLACE",
                "content": {"uri": layers["buildings"]["low"]},
                "children": fine_children,
            }
        )
    else:
        tile_children.extend(fine_children)

    tileset = {
        "asset": {
            "version": "1.1",
            "generator": "TheWorld Cross-Engine Exporter (Unreal / Unity / Cesium 3D Tiles 1.1)",
        },
        "geometricError": 1200.0,
        "root": {
            "boundingVolume": {"region": region_rad},
            "geometricError": 480.0,
            "refine": "ADD",
            "transform": enu_to_ecef_matrix_col_major(
                float(origin["lon"]),
                float(origin["lat"]),
                float(origin.get("altM", 0.0)),
            ),
            "children": tile_children,
        },
    }
    tileset_path = region_dir / "tileset.json"
    tileset_path.write_text(json.dumps(tileset, indent=2) + "\n", encoding="utf-8")

    # -----------------------------------------------------------------------
    # 2. Build Native `engine-manifest.json` (Unity meters & UE5 centimeters)
    # -----------------------------------------------------------------------
    landmark_transforms = []
    for lm in landmarks_list:
        enu = wgs84_to_enu_meters(origin, float(lm["lon"]), float(lm["lat"]), float(lm.get("baseAltM", 0.0)))
        yaw = float(lm.get("yawDeg", 0.0))
        sc = float(lm.get("scale", 1.0))
        landmark_transforms.append(
            {
                "id": lm["id"],
                "name": lm["name"],
                "nameEn": lm.get("nameEn", lm["name"]),
                "file": lm["file"],
                "wgs84": {"lon": lm["lon"], "lat": lm["lat"], "baseAltM": lm.get("baseAltM", 0.0)},
                "threejs": {
                    "positionM": [round(enu["eastM"], 3), round(enu["upM"], 3), round(-enu["northM"], 3)],
                    "rotationYDeg": yaw,
                    "scale": [sc, sc, sc],
                },
                "unity": {
                    "comment": "glTFast positionM in Unity meters (-X East, +Y Up, -Z North). worldEnuPositionM uses +X East, +Y Up, +Z North.",
                    "positionM": [round(-enu["eastM"], 3), round(enu["upM"], 3), round(-enu["northM"], 3)],
                    "worldEnuPositionM": [round(enu["eastM"], 3), round(enu["upM"], 3), round(enu["northM"], 3)],
                    "rotationEulerDeg": [0.0, round(-yaw, 3), 0.0],
                    "scale": [sc, sc, sc],
                },
                "unreal": {
                    "comment": "UE5 Left-Handed Z-Up Centimeters (+X North, +Y East, +Z Up) matching UE5 GeoReferencing ENU tangent plane",
                    "locationCm": [
                        round(enu["northM"] * 100.0, 2),
                        round(enu["eastM"] * 100.0, 2),
                        round(enu["upM"] * 100.0, 2),
                    ],
                    "rotationPYRDeg": [0.0, round(-yaw, 3), 0.0],
                    "scale": [sc, sc, sc],
                },
            }
        )

    engine_manifest = {
        "schemaVersion": "theworld.engine-export/v1",
        "regionId": manifest["id"],
        "name": manifest["name"],
        "nameEn": manifest["nameEn"],
        "wgs84Origin": origin,
        "bounds": manifest["bounds"],
        "ogc3DTileset": "tileset.json",
        "coordinateConventions": {
            "sourceGlb": "glTF 2.0 Standard Right-Handed Y-Up Meters (+X East, +Y Up, -Z North)",
            "unity": "Unity Left-Handed Y-Up Meters (1 unit = 1m). Supported via Cesium for Unity (tileset.json) or TheWorldRegionLoader.cs (glTFast).",
            "unreal": "UE5 Left-Handed Z-Up Centimeters (1 unit = 1cm). Supported via Cesium for Unreal (tileset.json) or import_theworld_region.py (Interchange + Nanite).",
        },
        "baseLayers": layers,
        "landmarks": landmark_transforms,
    }
    eng_path = region_dir / "engine-manifest.json"
    eng_path.write_text(json.dumps(engine_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"✓ Generated OGC 3D Tiles 1.1: {tileset_path}")
    print(f"✓ Generated Unity/UE5 descriptor: {eng_path} ({len(landmark_transforms)} landmarks)")

    if bundle_zip:
        bundle_zip.parent.mkdir(parents=True, exist_ok=True)
        repo_root = Path(__file__).resolve().parent.parent
        mat_dir = repo_root / "materials"
        with zipfile.ZipFile(bundle_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(region_dir.rglob("*")):
                if p.is_file() and not p.name.startswith("."):
                    zf.write(p, arcname=str(p.relative_to(repo_root)))
            if mat_dir.is_dir():
                for mp in sorted(mat_dir.rglob("*")):
                    if mp.is_file() and not mp.name.startswith("."):
                        zf.write(mp, arcname=str(mp.relative_to(repo_root)))
        print(f"✓ Packaged standalone engine + PBR material bundle: {bundle_zip} ({bundle_zip.stat().st_size / (1024*1024):.2f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export TheWorld region for Unreal Engine 5, Unity & Cesium 3D Tiles 1.1.")
    parser.add_argument(
        "--region-dir",
        help="Path to one region directory (default: all local regions)",
    )
    parser.add_argument(
        "--zip",
        default="",
        help="Optional output .zip bundle path for offline Unity/UE5 distribution",
    )
    args = parser.parse_args()
    if args.region_dir:
        export_region(Path(args.region_dir), Path(args.zip) if args.zip else None)
    elif args.zip:
        parser.error("--zip requires --region-dir")
    else:
        from sync_building_provenance import REPO_ROOT, find_region_dirs
        regions = list(find_region_dirs(REPO_ROOT))
        for region in regions:
            export_region(region)
        for city_dir in sorted({region.parent for region in regions}):
            if not (city_dir / "metro.json").exists():
                continue
            from export_shanghai_metro import export_metro
            export_metro(city_dir=city_dir)


if __name__ == "__main__":
    main()
