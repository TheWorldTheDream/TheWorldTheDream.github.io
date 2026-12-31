#!/usr/bin/env python3
"""Read the Lujiazui windows of two public COGs for build_region.py.

Install numpy and rasterio, then run from the repository root. By default GDAL
uses HTTP range requests. --dem-tif and --landcover-tif accept local copies.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from rasterio.windows import Window


BOUNDS = (121.488, 31.233, 121.508, 31.2488)
EXTENT = (121.48, 31.21, 121.56, 31.26)
DEM_TILE = "Copernicus_DSM_COG_10_N31_00_E121_00_DEM"
DEM = {
    "name": "Copernicus DEM GLO-30 (2021, ESA / DLR / Airbus)",
    "license": "COP-DEM-GLO-30-F",
    "licenseUrl": "https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM",
    "url": "https://doi.org/10.5270/ESA-c5d3d65",
    "source": f"https://copernicus-dem-30m.s3.amazonaws.com/{DEM_TILE}/{DEM_TILE}.tif",
    "notes": "EGM2008 DSM cropped for building height estimates and filtered for terrain. "
             "Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 "
             "provided under COPERNICUS by the European Union and ESA; all rights reserved.",
}
COVER = {
    "name": "ESA WorldCover 2021 v200 (Zanaga et al., 2022)",
    "license": "CC-BY-4.0",
    "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
    "url": "https://doi.org/10.5281/zenodo.7254221",
    "source": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N30E120_Map.tif",
    "notes": "© ESA WorldCover project 2021. Cropped and aggregated by modal class for ground estimation and terrain shading.",
}


def read_grid(path, bounds, shape, method, *, native_origin=None):
    with rasterio.open(path) as src:
        w, s, e, n = bounds
        left, bottom, right, top = src.bounds
        if src.crs.to_epsg() != 4326 or not (left <= w < e <= right and bottom <= s < n <= top):
            raise ValueError(f"Expected a WGS84 tile covering {bounds}: {path}")
        # Read native resolution, including a one-pixel interpolation halo.
        # Downsample categorical labels directly, never from COG overviews.
        subset = src.window(*bounds)
        window = Window(int(subset.col_off) - 1, int(subset.row_off) - 1,
                        int(subset.width) + 4, int(subset.height) + 4)
        data = src.read(1, window=window)
        grid = np.empty(shape, dtype=data.dtype)
        transform = src.window_transform(window)
        if native_origin is not None:
            # A cached crop can shift a pixel edge by one floating-point unit.
            # Restore the original geotransform before resolving modal ties.
            native = rasterio.Affine.translation(*native_origin) * rasterio.Affine.scale(transform.a, transform.e)
            col, row = ~native * (transform.c, transform.f)
            transform = native * rasterio.Affine.translation(round(col), round(row))
        reproject(data, grid, src_crs=src.crs, src_transform=transform,
                  dst_crs=src.crs, dst_transform=rasterio.transform.from_bounds(*bounds, *shape[::-1]),
                  resampling=method, src_nodata=src.nodata)
        if np.any(grid == src.nodata) or not np.isfinite(grid).all():
            raise ValueError(f"Missing raster samples in {path}")
        return grid


def estimate_ground(dsm, cover):
    """Low-relief floodplain estimate, not a survey DTM. Water is carved from OSM later."""
    # Exclude classified water and non-positive bank/void samples. A moving
    # lower quartile over ~1 km keeps tall rooftops out of the ground mesh.
    land = np.where((cover != 80) & (dsm > 0), dsm, np.nan)
    if np.isnan(land).all():
        raise ValueError("No valid land elevations within this extent")
    center = np.nanpercentile(land, 25)
    padded = np.pad(land, 16, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (33, 33))
    # Subsample each window to limit peak memory. The extra central prior
    # also handles windows with no dry cells in the river channel.
    ground = np.empty(dsm.shape, dtype=float)
    # Process strips so the metro-wide raster does not expand to 122 copies
    # of the whole map. The windows still see their full neighbourhood.
    for start in range(0, dsm.shape[0], 16):
        strip = ground[start:start+16]
        samples = windows[start:start+16, :, 1::3, 1::3].reshape(*strip.shape, -1)
        samples = np.concatenate((samples, np.full((*strip.shape, 1), center)), axis=2)
        strip[:] = np.nanpercentile(samples, 25, axis=2)
    # Limit residual skyline bias before smoothing over ~300 m in each axis.
    ground = ground.clip(center - 1.5, center + 1.5)
    radius = 33
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / 11) ** 2)
    kernel /= kernel.sum()
    for axis in (0, 1):
        ground = np.apply_along_axis(
            lambda a: np.convolve(np.pad(a, radius, mode="edge"), kernel, "valid"), axis, ground
        )
    return ground


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bounds", nargs=4, type=float, default=BOUNDS, metavar=("W", "S", "E", "N"))
    parser.add_argument("--dem-tif", default=DEM["source"])
    parser.add_argument("--landcover-tif", default=COVER["source"])
    parser.add_argument("--out-dir", type=Path, default=Path("raw-sources/pudong/raster"))
    args = parser.parse_args()
    w, s, e, n = args.bounds
    if not (EXTENT[0] <= w < e <= EXTENT[2] and EXTENT[1] <= s < n <= EXTENT[3]):
        parser.error(f"Bounds must lie within {EXTENT}")
    shape = (round((n - s) * 3600), round((e - w) * 3600))
    if min(shape) < 2:
        parser.error("Extent must include at least two DSM samples per axis")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        dsm = read_grid(args.dem_tif, args.bounds, shape, Resampling.bilinear)
        cover = read_grid(args.landcover_tif, args.bounds, shape, Resampling.mode)
    ground = estimate_ground(dsm, cover)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, array, source in [("dem", dsm, DEM), ("landcover", cover, COVER), ("ground", ground, DEM)]:
        payload = {"bounds": args.bounds, "width": shape[1], "height": shape[0], "attribution": source}
        if name != "landcover":
            array = array.astype(float).round(4)
            payload["stats"] = {"minM": float(array.min()), "maxM": float(array.max())}
        payload["values"] = array.ravel().tolist()
        path = args.out_dir / f"{name}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
        print(f"{path}: {shape[1]} × {shape[0]}", payload.get("stats", ""))


if __name__ == "__main__":
    main()
