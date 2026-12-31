#!/usr/bin/env python3
"""Compile central Shanghai raster inputs for build_region.py (NumPy, Rasterio).

Run from the repository root, e.g.
python3 pipeline/prepare_shanghai_raster.py --district huangpu --bounds 121.482 31.229 121.495 31.246

The shared cache holds cropped native-resolution GeoTIFFs. All outputs stay
under raw-sources by default. Copy the dem and landcover attribution objects
into the region manifest. Set waterLevelM to 0 for the connected Huangpu and
Suzhou Creek surfaces. Build the actual shoreline from OSM polygons.
"""

import argparse
import fcntl
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window

from prepare_pudong_raster import COVER, DEM, estimate_ground, read_grid


EXTENT = (121.28, 31.08, 121.66, 31.40)
DISTRICTS = ("huangpu", "xuhui", "jingan", "changning", "putuo", "hongkou", "yangpu")


def cache_tile(cache, source):
    """Serialize the initial COG window download and publish only complete files."""
    url = source["source"]
    target = cache / Path(url).name
    with target.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if target.is_file():
            return target
        print(f"Fetching {url}", flush=True)
        with rasterio.open(url) as src, TemporaryDirectory(dir=cache) as tmp:
            box = src.window(*EXTENT)
            # Extra pixels supply the interpolation halo required by read_grid.
            window = Window(int(box.col_off) - 4, int(box.row_off) - 4,
                            int(box.width) + 10, int(box.height) + 10)
            values = src.read(1, window=window)
            path = Path(tmp) / target.name
            with rasterio.open(path, "w", driver="GTiff", width=window.width,
                               height=window.height, count=1, dtype=values.dtype,
                               crs=src.crs, transform=src.window_transform(window),
                               nodata=src.nodata, compress="deflate", tiled=True) as dest:
                dest.write(values, 1)
            path.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--district", required=True, choices=DISTRICTS)
    parser.add_argument("--bounds", nargs=4, required=True, type=float, metavar=("W", "S", "E", "N"))
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--cache-dir", type=Path, default=Path("raw-sources/shanghai/raster"))
    args = parser.parse_args()
    w, s, e, n = args.bounds
    if not (EXTENT[0] <= w < e <= EXTENT[2] and EXTENT[1] <= s < n <= EXTENT[3]):
        parser.error(f"Bounds must lie within {EXTENT}")
    shape = (round((n - s) * 3600), round((e - w) * 3600))
    if min(shape) < 2:
        parser.error("Extent must include at least two DSM samples per axis")
    out = args.out_dir or Path("raw-sources") / args.district / "raster"
    out.mkdir(parents=True, exist_ok=True)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        dsm = read_grid(cache_tile(args.cache_dir, DEM), args.bounds, shape, Resampling.bilinear)
        cover = read_grid(cache_tile(args.cache_dir, COVER), args.bounds, shape, Resampling.mode)
    ground = estimate_ground(dsm, cover)
    with (out / ".write.lock").open("a") as lock, TemporaryDirectory(dir=out) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, array, source in [("dem", dsm, DEM), ("landcover", cover, COVER), ("ground", ground, DEM)]:
            payload = {"bounds": args.bounds, "width": shape[1], "height": shape[0], "attribution": source}
            if name != "landcover":
                array = array.astype(float).round(4)
                payload["stats"] = {"minM": float(array.min()), "maxM": float(array.max())}
            payload["values"] = array.ravel().tolist()
            path = Path(tmp) / f"{name}.json"
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            path.write_text(data + "\n", encoding="utf-8")
            path.replace(out / path.name)
            print(out / path.name, shape[::-1], payload.get("stats", ""))


if __name__ == "__main__":
    main()
