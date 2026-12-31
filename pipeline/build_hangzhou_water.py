#!/usr/bin/env python3
"""Build Hangzhou water meshes from OSM vector boundaries, never raster cells.

The wide OSM extract is prepared by prepare_hangzhou_4districts.py. The
existing DEM/landcover still supplies local water stage and terrain elevations.
Run this script to repair only water in the four already compiled districts.
"""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import shape

from gltf_util import MeshBuilder, write_glb
from vector_shoreline import _mesh


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "raw-sources/hangzhou"
CITY = ROOT / "asia/china/zhejiang/hangzhou"


def water_features(wide_source, local_features):
    if wide_source.is_file():
        return json.loads(wide_source.read_text())["features"] + list(local_features)
    return list(local_features)


def channel_width(properties):
    kind = properties.get("waterway")
    # Only open mapped waterways are eligible. Explicit widths take precedence;
    # narrow defaults retain mapped channels whose banks have not been surveyed.
    defaults = {"river": 8.0, "canal": 4.0, "stream": 2.0}
    if kind not in defaults or properties.get("tunnel") not in (None, "no") or properties.get("covered") == "yes":
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:m)?\s*", str(properties.get("width", "")))
    if kind == "stream" and not match:
        return None
    return min(40.0, float(match[1])) if match else defaults[kind]


def osm_water_geometry(features, enu, bounds, core_bounds):
    """Union clipped polygons (including interior rings) and open channel lines."""
    def project(coords):
        return (coords - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]

    west, south, east, north = bounds
    geographic_box = sh.box(west, south, east, north)
    clip = sh.transform(geographic_box, project)
    core = sh.transform(sh.box(*core_bounds), project)
    broad_district = sh.area(core) > 300_000_000
    detail_tolerance = 3.0 if broad_district else 0.75
    polygons, channels, widths = [], [], []
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("intermittent") == "yes" or not feature.get("geometry"):
            continue
        geom = shape(feature["geometry"])
        if geom.is_empty or not geom.intersects(geographic_box):
            continue
        local = sh.transform(sh.make_valid(geom), project)
        if geom.geom_type in ("Polygon", "MultiPolygon"):
            polygons.append(sh.intersection(local, clip))
        elif geom.geom_type in ("LineString", "MultiLineString"):
            width = channel_width(props)
            if width and width > 0:
                # Unsurveyed narrow channels are useful at street scale. The
                # distant terrain retains actual mapped water polygons instead.
                channel_extent = clip if props.get("width") and width >= 8 else core
                centerline = sh.simplify(local, detail_tolerance, preserve_topology=True)
                channels.append(sh.intersection(centerline, channel_extent))
                widths.append(width)
    polygon_water = sh.union_all(polygons)
    # Preserve mapped shorelines throughout the district. Beyond the detailed
    # extent, keep larger water bodies and simplify sub-pixel shoreline details.
    context_parts = sh.get_parts(sh.difference(polygon_water, core))
    context_parts = context_parts[sh.area(context_parts) >= 150.0]
    simplified_context = sh.simplify(context_parts, 6.0, preserve_topology=True)
    core_water = sh.intersection(polygon_water, core)
    core_water = sh.intersection(sh.simplify(core_water, detail_tolerance, preserve_topology=True), core)
    polygon_water = sh.union(core_water,
                             sh.difference(sh.union_all(simplified_context), core))
    # Avoid putting an inferred ribbon over a river that already has true banks.
    # Only buffer the unmapped portions of OSM channel centre lines.
    if channels:
        local_lines = np.asarray(channels, dtype=object)
        local_lines = sh.difference(local_lines, polygon_water)
        buffered = sh.buffer(local_lines, np.asarray(widths) * .5, quad_segs=1, cap_style="flat", join_style="mitre", mitre_limit=2)
        channel_water = sh.intersection(sh.union_all(buffered), clip)
        water = sh.union(polygon_water, channel_water)
    else:
        water = polygon_water
    # Remove collection artefacts consisting solely of boundary points or lines.
    water = sh.union_all([part for part in sh.get_parts(water) if part.geom_type in ("Polygon", "MultiPolygon")])
    return water, polygon_water


def sample_terrain(lons, lats, values, ll):
    """Interpolate the same adaptive diagonal used by build_terrain_glb."""
    cols = np.clip(np.searchsorted(lons, ll[:, 0], side="right") - 1, 0, len(lons) - 2)
    rows = np.clip(np.searchsorted(-lats, -ll[:, 1], side="right") - 1, 0, len(lats) - 2)
    x = np.clip((ll[:, 0] - lons[cols]) / (lons[cols + 1] - lons[cols]), 0, 1)
    z = np.clip((ll[:, 1] - lats[rows]) / (lats[rows + 1] - lats[rows]), 0, 1)
    a, b = values[rows, cols], values[rows, cols + 1]
    c, d = values[rows + 1, cols], values[rows + 1, cols + 1]
    anti = np.abs(b - c) < np.abs(a - d)
    main_height = np.where(x <= z, a + (c - a) * z + (d - c) * x, a + (b - a) * x + (d - b) * z)
    anti_height = np.where(x + z <= 1, a + (b - a) * x + (c - a) * z, d + (c - d) * (1 - x) + (b - d) * (1 - z))
    return np.where(anti, anti_height, main_height)


def build_water(out_path, local_features, dem, ground, lc, enu, water_stage, wide_source=SOURCE / "wide-water.geojson"):
    from build_region import _eval_extended_terrain_grid

    lons, lats, heights, stage, _, _, _, _ = _eval_extended_terrain_grid(
        dem, ground, lc, 212, 196, skirt_rings=16, water_elev_arr=water_stage)
    # Render wider context only where real OSM data exists, and never extend
    # the water beyond the terrain extent or synthesize a river from landcover.
    context_path = wide_source.with_name("wide-context.npz")
    if wide_source.is_file() and context_path.is_file():
        with np.load(context_path) as context:
            w, s, e, n = context["bounds"]
        bounds = [max(w, lons[0]), max(s, lats[-1]), min(e, lons[-1]), min(n, lats[0])]
    else:
        bounds = dem.bounds
    water, polygon_water = osm_water_geometry(water_features(wide_source, local_features), enu, bounds, dem.bounds)
    if water.is_empty:
        raise ValueError(f"No mapped water in {out_path}")

    # Split broad water bodies into a regular mesh before constrained
    # triangulation so the sampled hydraulic gradient is retained along rivers.
    left, top, right, bottom = water.bounds
    step = 700.0
    xs = np.arange(np.floor(left / step) * step, right + step, step)
    zs = np.arange(np.floor(top / step) * step, bottom + step, step)
    cells = sh.box(xs[:-1], zs[:-1, None], xs[1:], zs[1:, None]).ravel()
    sh.prepare(water)
    wet_cells = sh.intersection(cells[sh.intersects(water, cells)], water)
    wet_cells = wet_cells[sh.area(wet_cells) > 0.001]
    points, indices = _mesh(wet_cells)
    triangles = points[indices].astype(np.float64)
    edge_a = triangles[:, 1] - triangles[:, 0]
    edge_b = triangles[:, 2] - triangles[:, 0]
    mesh_area = np.abs(edge_a[:, 0] * edge_b[:, 1] - edge_a[:, 1] * edge_b[:, 0]).sum() * .5
    if abs(mesh_area - sh.area(water)) > max(1.0, sh.area(water) * .0001):
        raise ValueError("Triangulated water footprint differs from the OSM union")
    centers = triangles.mean(axis=1)
    if not np.all(sh.contains_xy(sh.buffer(water, .05), centers[:, 0], centers[:, 1])):
        raise ValueError("A water triangle lies outside the mapped water boundaries")
    ll = points / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
    terrain_height = sample_terrain(lons, lats, heights, ll)
    hydraulic_height = sample_terrain(lons, lats, stage, ll)
    elevations = np.maximum(hydraulic_height, terrain_height + .16)
    positions = np.insert(points, 1, elevations, axis=1)
    normals = np.tile([0.0, 1.0, 0.0], (len(points), 1)).astype(np.float32)
    mesh = MeshBuilder("water_surface", base_color=(.07, .34, .52, .94), metallic=.35,
                       roughness=.14, double_sided=True, alpha_mode="BLEND")
    mesh.add_mesh(positions, indices.ravel(), nor=normals, uv=points * .012)
    stats = write_glb(out_path, [mesh], scene_name="OSMVectorWater")
    stats["waterModel"] = {
        "source": "OpenStreetMap water polygons and open waterways (ODbL-1.0)",
        "method": "Constrained triangulation of mapped banks and polygon holes; width-tagged streams and conservative river/canal buffers where banks are unmapped; no raster-cell water planes.",
        "shorelineSimplificationM": {"detailed": 3.0 if (dem.bounds[2] - dem.bounds[0]) * enu.m_per_lon * (dem.bounds[3] - dem.bounds[1]) * enu.m_per_lat > 300_000_000 else .75, "context": 6.0},
        "mappedAreaM2": round(float(sh.area(polygon_water)), 2),
        "surfaceAreaM2": round(float(sh.area(water)), 2),
        "elevationMethod": "Local source DEM-derived hydraulic field and rendered terrain clearance; approximate, not surveyed water-level measurements.",
    }
    print(f"  mapped water {sh.area(polygon_water) / 1e6:.3f} km²; with channel widths {sh.area(water) / 1e6:.3f} km²; {stats['triangles']:,} triangles")
    return stats


def repair_region(slug):
    from build_region import LocalENU, RasterGrid, compute_bare_ground, compute_water_elevation_field

    raw = SOURCE / slug
    region = CITY / slug
    manifest_path = region / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    origin = manifest["origin"]
    enu = LocalENU(origin["lon"], origin["lat"], origin.get("altM", 0.0))
    dem = RasterGrid(json.loads((raw / "dem.json").read_text()))
    lc = RasterGrid(json.loads((raw / "landcover.json").read_text()))
    stage = compute_water_elevation_field(dem, lc)
    ground = compute_bare_ground(dem, lc, stage)
    with zipfile.ZipFile(raw / "osm.zip") as archive:
        local = [feature for name in archive.namelist() if name.endswith(("/water.geojson", "/channel.geojson"))
                 for feature in json.loads(archive.read(name))["features"]]
    print(f"Building {slug} water…", flush=True)
    stats = build_water(region / manifest["layers"]["water"], local, dem, ground, lc, enu, stage)
    # Read again to preserve changes to unrelated manifest fields while building.
    manifest = json.loads(manifest_path.read_text())
    manifest["stats"]["bytes"]["water"] = stats["bytes"]
    manifest["stats"]["triangles"]["water"] = stats["triangles"]
    manifest["waterModel"] = stats["waterModel"]
    digest = hashlib.sha256()
    for path in sorted(region.glob("*/*.glb")):
        digest.update(path.read_bytes())
    digest.update((region / manifest["layers"]["landmarks"]).read_bytes())
    manifest["buildId"] = "v5-" + digest.hexdigest()[:12]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("districts", nargs="*", default=["binjiang", "shangcheng", "xiaoshan", "xihu"])
    args = parser.parse_args()
    for district in args.districts:
        repair_region(district)
