#!/usr/bin/env python3
"""Build one continuous EGM2008 ground estimate across central Shanghai.

Run python3 pipeline/prepare_shanghai_metro_raster.py from the repository root
with NumPy, Rasterio and the eight district manifests. The public GeoTIFFs are
cached by prepare_shanghai_raster. No earlier district build outputs are needed.

Copernicus GLO-30 measures rooftops and tree canopies as well as the ground.
This is a smoothed floodplain estimate, not surveyed road levels, embankments
or bathymetry. Cut banks from OSM separately, with the Huangpu surface at 0 m.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling

from prepare_pudong_raster import COVER, DEM, estimate_ground, read_grid
from prepare_shanghai_raster import DISTRICTS, EXTENT, cache_tile

BOUNDS = (121.404, 31.161, 121.541, 31.265)
FEATHER_M = 200.0


def read_layers(bounds, dem_path, cover_path, *, cover_origin=None):
    w, s, e, n = bounds
    shape = round((n-s)*3600), round((e-w)*3600)
    if min(shape) < 2:
        raise ValueError(f"At least two DSM samples per axis required for {bounds}")
    dsm = read_grid(dem_path, bounds, shape, Resampling.bilinear)
    cover = read_grid(cover_path, bounds, shape, Resampling.mode, native_origin=cover_origin)
    return dsm, cover


def bilinear(grid, x, y):
    """Bilinear pixel-centre lookup, extending each border by its nearest sample."""
    x = np.clip(x * grid.shape[1] - .5, 0, grid.shape[1]-1)
    y = np.clip(y * grid.shape[0] - .5, 0, grid.shape[0]-1)
    i = np.minimum(x.astype(int), grid.shape[1]-2)
    j = np.minimum(y.astype(int), grid.shape[0]-2)
    tx, ty = x-i, y-j
    return ((1-ty) * ((1-tx)*grid[j, i] + tx*grid[j, i+1])
            + ty * ((1-tx)*grid[j+1, i] + tx*grid[j+1, i+1]))


def blend_districts(ground, bounds, districts, dem_path, cover_path):
    """Match district grades at their cores and fade out across the outer apron."""
    west, south, east, north = bounds
    rows, cols = ground.shape
    x = west + (np.arange(cols)+.5)*(east-west)/cols
    y = north - (np.arange(rows)+.5)*(north-south)/rows
    total = np.zeros_like(ground)
    weighted = np.zeros_like(ground)
    coverage = np.zeros_like(ground)
    for name, (w, s, e, n) in districts.items():
        # Distance to the nearest edge, in local metres. Only sample the area
        # occupied by this district or its 200 m transition.
        dx = np.minimum(x-w, e-x)*95290
        dy = np.minimum(y-s, n-y)*110860
        area = np.ix_(dy > -FEATHER_M, dx > -FEATHER_M)
        j, i = area
        if not j.size or not i.size:
            continue
        # Pudong sampled the original N30E120 GeoTIFF starting at 120°E,
        # 33°N. The other districts sampled our central Shanghai cache.
        origin = (120, 33) if name == "pudong" else None
        layers = read_layers((w, s, e, n), dem_path, cover_path, cover_origin=origin)
        local = estimate_ground(*layers).round(4)
        samples = bilinear(local, (x[i]-w)/(e-w), (n-y[j])/(n-s))
        margin = np.minimum(dx[i], dy[j])
        t = np.clip(1+margin/FEATHER_M, 0, 1)
        alpha = t*t*(3-2*t)
        # Overlapping cores (Bund, Lujiazui and North Bund) are blended in
        # proportion to distance inside their bounds, independent of draw order.
        weight = alpha*np.exp(np.minimum(margin, FEATHER_M)/45)
        weighted[area] += weight*samples
        total[area] += weight
        coverage[area] = np.maximum(coverage[area], alpha)
        print(f"{name}: {local.min():.3f}–{local.max():.3f} m")
    merged = np.divide(weighted, total, out=np.zeros_like(ground), where=total > 0)
    return (1-coverage)*ground + coverage*merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bounds", nargs=4, type=float, default=BOUNDS, metavar=("W", "S", "E", "N"))
    parser.add_argument("--cache-dir", type=Path, default=Path("raw-sources/shanghai/raster"))
    parser.add_argument("--out-dir", type=Path, default=Path("raw-sources/shanghai/metro/raster"))
    parser.add_argument("--city-dir", type=Path, default=Path("asia/china/shanghai/shanghai"))
    args = parser.parse_args()
    w, s, e, n = args.bounds
    if not (EXTENT[0] <= w < e <= EXTENT[2] and EXTENT[1] <= s < n <= EXTENT[3]):
        parser.error(f"Bounds must lie within {EXTENT}")
    districts = {
        name: json.loads((args.city_dir / name / "manifest.json").read_text(encoding="utf-8"))["bounds"]
        for name in (*DISTRICTS, "pudong")
    }
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        tiles = cache_tile(args.cache_dir, DEM), cache_tile(args.cache_dir, COVER)
        dsm, cover = read_layers(args.bounds, *tiles)
        ground = blend_districts(estimate_ground(dsm, cover), args.bounds, districts, *tiles)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, array, source in [("dem", dsm, DEM), ("landcover", cover, COVER), ("ground", ground, DEM)]:
        h, w = array.shape
        payload = {"bounds": args.bounds, "width": w, "height": h, "attribution": source}
        if name == "ground":
            payload["processing"] = {
                "method": "Positive non-water DSM lower quartile, 33-cell neighbourhood sampled at stride 3, "
                          "limited to ±1.5 m around the regional quartile, Gaussian sigma 11 cells. "
                          "District fits are blended over the citywide estimate. No surveyed spot heights.",
                "districtBounds": districts, "transitionM": FEATHER_M,
            }
        if name != "landcover":
            array = array.astype(float).round(4)
            payload["stats"] = {"minM": float(array.min()), "maxM": float(array.max())}
        payload["values"] = array.ravel().tolist()
        path = args.out_dir / f"{name}.json"
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        path.write_text(data + "\n", encoding="utf-8")
        print(path, (w, h), payload.get("stats", ""))


if __name__ == "__main__":
    main()
