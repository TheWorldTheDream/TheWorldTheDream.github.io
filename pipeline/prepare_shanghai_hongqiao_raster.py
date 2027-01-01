#!/usr/bin/env python3
"""Prepare the airport's GLO-30 surface, estimated ground and WorldCover grids."""
import json
from pathlib import Path

import rasterio
from rasterio.enums import Resampling
from prepare_shanghai_raster import COVER, DEM, cache_tile, estimate_ground, read_grid

BOUNDS = (121.3125, 31.174, 121.349, 31.221)
CACHE = Path("raw-sources/shanghai/raster")
OUT = Path("raw-sources/shanghai/hongqiao-airport/raster")


def main():
    west, south, east, north = BOUNDS
    shape = (round((north - south) * 3600), round((east - west) * 3600))
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        dsm = read_grid(cache_tile(CACHE, DEM), BOUNDS, shape, Resampling.bilinear)
        cover = read_grid(cache_tile(CACHE, COVER), BOUNDS, shape, Resampling.mode)
    ground = estimate_ground(dsm, cover)
    for name, array, attribution in (("dem", dsm, DEM), ("ground", ground, DEM),
                                      ("landcover", cover, COVER)):
        payload = {"bounds": BOUNDS, "width": shape[1], "height": shape[0],
                   "attribution": attribution}
        if name != "landcover":
            payload["stats"] = {"minM": float(array.min()), "maxM": float(array.max())}
        payload["values"] = array.astype(float).round(4).ravel().tolist()
        (OUT / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False,
                separators=(",", ":"), allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
