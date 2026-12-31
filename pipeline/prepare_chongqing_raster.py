#!/usr/bin/env python3
"""Read open Chongqing DSM / land cover and estimate a slope-aware urban surface.

Install numpy and rasterio. Example from the repository root:
python3 pipeline/prepare_chongqing_raster.py --district liangjiang --bounds 106.561 29.573 106.586 29.588

Use --district metro for raw-sources/chongqing/metro/raster, or --out-dir
to specify another output path. The same native one-arc-second lattice and
finite filter halo give identical values wherever district rasters overlap.
Feed dem.json, landcover.json and ground.json to build_region.py. Their bounds
are the actual mesh extent, sampleBounds the pixel edges including the halo.

For along-channel observations, run prepare_chongqing_osm.py --cache first,
then python3 pipeline/prepare_chongqing_raster.py --profiles. This also writes
the OSM and raster source credits alongside the observations.
"""

import argparse
import fcntl
import json
import math
import zipfile
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.windows import Window

from prepare_pudong_raster import COVER, DEM

CACHE = Path("raw-sources/chongqing/raster")
CHANNELS = Path("raw-sources/chongqing/osm/central.zip")
PROFILE_BOUNDS = (106.31, 29.315, 106.665, 29.87)
HALO = 3
FILTER_PAD = 16
BLOCK = 1024


def source_url(dem, west, south):
    if dem:
        tile = f"Copernicus_DSM_COG_10_N{south:02d}_00_E{west:03d}_00_DEM"
        return f"https://copernicus-dem-30m.s3.amazonaws.com/{tile}/{tile}.tif"
    tile = f"ESA_WorldCover_10m_2021_v200_N{south:02d}E{west:03d}_Map"
    return f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/{tile}.tif"


def read_source(cache, dem, bounds):
    """Mosaic native COG blocks by integer column (east) and row (south).

    DEM pixel centres lie on integer arc seconds. WorldCover pixel edges
    lie on the 1/12000 degree grid. Rows are negative in the N hemisphere.
    """
    x0, y0, x1, y1 = bounds
    step, size = (1, 3600) if dem else (3, 36000)
    out = np.empty((y1 - y0, x1 - x0), dtype=np.float32 if dem else np.uint8)
    urls = []
    for row in range(y0 // size, (y1 - 1) // size + 1):
        for col in range(x0 // size, (x1 - 1) // size + 1):
            west, south = step * col, -step * (row + 1)
            url = source_url(dem, west, south)
            urls.append(url)
            dx, dy = col * size, row * size
            x, y = max(x0 - dx, 0), max(y0 - dy, 0)
            right, bottom = min(x1 - dx, size), min(y1 - dy, size)
            with ExitStack() as stack:
                src = None
                for r in range(y // BLOCK * BLOCK, bottom, BLOCK):
                    for c in range(x // BLOCK * BLOCK, right, BLOCK):
                        path = cache / f"{Path(url).stem}-{r}-{c}.npy"
                        with path.with_suffix(".lock").open("a") as lock:
                            fcntl.flock(lock, fcntl.LOCK_EX)
                            if not path.exists():
                                if src is None:
                                    src = stack.enter_context(rasterio.open(url))
                                    origin = (src.xy(0, 0) if dem else (src.bounds.left, src.bounds.top))
                                    if (src.shape != (size, size) or src.crs.to_epsg() != 4326 or
                                            not np.allclose(origin, [west, south + step], atol=1e-9, rtol=0)):
                                        raise ValueError(f"Unexpected georeferencing: {url}")
                                chunk = src.read(1, window=Window(c, r, BLOCK, BLOCK))
                                if not np.isfinite(chunk).all() or chunk.shape != (min(BLOCK, size-r), min(BLOCK, size-c)):
                                    raise ValueError(f"Invalid COG block: {path}")
                                with TemporaryDirectory(dir=cache) as tmp:
                                    part = Path(tmp) / path.name
                                    np.save(part, chunk, allow_pickle=False)
                                    part.replace(path)
                        a = np.load(path, mmap_mode="r", allow_pickle=False)
                        i, j = max(r, y), max(c, x)
                        k, l = min(r + BLOCK, bottom), min(c + BLOCK, right)
                        out[dy+i-y0:dy+k-y0, dx+j-x0:dx+l-x0] = a[i-r:k-r, j-c:l-c]
    if np.min(out) <= 0:
        raise ValueError(f"Missing samples in {urls}")
    return out, urls


def read_cover(cache, bounds):
    """Mode of 9–16 native WorldCover pixels per DSM post, deterministic lowest-class tie break."""
    x0, y0, x1, y1 = bounds
    # Assign native pixel centres (i+0.5)*0.3 arcsec to the nearest DSM post.
    # First index in bin p = ceil((p-0.5)/0.3-0.5).
    xs = (20 * np.arange(x0, x1+1) - 8) // 6
    ys = (20 * np.arange(y0, y1+1) - 8) // 6
    data, urls = read_source(cache, False, (xs[0], ys[0], xs[-1], ys[-1]))
    counts = np.zeros((y1-y0, x1-x0), dtype=np.uint8)
    classes = np.zeros_like(counts)
    for label in np.unique(data):
        a = np.add.reduceat(data == label, xs[:-1] - xs[0], axis=1, dtype=np.uint8)
        b = np.add.reduceat(a, ys[:-1] - ys[0], axis=0, dtype=np.uint8)
        classes[b > counts] = label
        np.maximum(counts, b, out=counts)
    return classes, urls


def read_grids(cache, bounds):
    w, s, e, n = bounds
    pad = HALO + FILTER_PAD
    x0, y0 = math.floor(w * 3600) - pad, math.floor(-n * 3600) - pad
    x1, y1 = math.ceil(e * 3600) + pad + 1, math.ceil(-s * 3600) + pad + 1
    limits = (x0, y0, x1, y1)
    # With slow range requests a COG block can be truncated even on HTTP 206.
    # Reopen after a read error. Previously complete blocks stay cached.
    for attempt in range(3):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3",
                              GDAL_HTTP_RETRY_DELAY="1", GDAL_HTTP_TIMEOUT="180"):
                dsm, dem_urls = read_source(cache, True, limits)
                cover, cover_urls = read_cover(cache, limits)
            break
        except rasterio.errors.RasterioIOError:
            if attempt == 2:
                raise
    sample_bounds = [(x0+FILTER_PAD-0.5)/3600, -(y1-FILTER_PAD-0.5)/3600,
                     (x1-FILTER_PAD-0.5)/3600, -(y0+FILTER_PAD-0.5)/3600]
    return dsm, cover, sample_bounds, dem_urls, cover_urls


def blur(a):
    """Separable binomial 3×3 kernel. Padded cells are discarded after filtering."""
    for axis in (0, 1):
        a = (np.roll(a, 1, axis) + 2*a + np.roll(a, -1, axis)) * 0.25
    return a


def estimate_ground(dsm, cover):
    """Reject rooftop peaks relative to slopes, preserving broad relief.

    Opposite observations on a planar hillside predict the centre exactly,
    regardless of slope. Near a bank discard pairs that include water. Take
    the lower fifth of these predictions on built-up surfaces. On natural
    ridges only damp isolated spikes against the nearest opposing pairs.
    """
    water = cover == 80
    land = np.where(water, np.nan, dsm)
    urban = blur((cover == 50).astype(np.float32))
    influence = np.clip(1.5 * urban + 0.45 * (cover == 50), 0, 1)
    pairs = [(1, 0), (0, 1), (1, 1), (1, -1)]
    offsets = [(r*i, r*j) for r in (1, 2, 3, 5) for i, j in pairs]
    offsets += [(r*i, r*j) for r in (1, 2, 3) for i, j in [(1, 2), (2, 1), (1, -2), (2, -1)]]
    # Work on row strips so that the metro mosaic has bounded working memory.
    radius = 6
    p = np.pad(land, radius, mode="edge")
    estimate = np.empty_like(dsm)
    for start in range(0, len(dsm), 64):
        part = dsm[start:start+64]
        def shift(i, j):
            y, x = radius + start + i, radius + j
            return p[y:y+len(part), x:x+part.shape[1]]
        pred = np.stack([(shift(i, j) + shift(-i, -j)) * 0.5 for i, j in offsets], axis=-1)
        local = np.sort(pred[:, :, :4], axis=2)
        ridge = np.where(np.isfinite(local[:, :, 2]), local[:, :, 2], part)
        valid = np.sum(np.isfinite(pred), axis=2)
        pred.sort(axis=2)
        low = np.take_along_axis(pred, (valid // 5)[:, :, None], axis=2)[:, :, 0]
        low = np.where(valid >= 4, low, ridge)
        weight = influence[start:start+64]
        estimate[start:start+64] = part - (
            weight * np.maximum(0, part - low - 1.5) +
            (1 - weight) * np.maximum(0, part - ridge - 5.0)
        )
    # Avoid mixing broad river beds into steep banks. Smooth the urban
    # residual over ~one DSM sample and leave forested slopes largely intact.
    dry = (~water).astype(np.float32)
    support = np.maximum(blur(dry), 0.01)
    for _ in range(2):
        smooth = blur(estimate * dry) / support
        estimate += (smooth - estimate) * (0.1 + 0.9 * influence) * dry
    # The DSM includes hydrologically flattened rivers and upland ponds at
    # different elevations. Preserve them. OSM determines rendered shorelines.
    return np.where(water, dsm, estimate)


def stats(dsm, ground, cover):
    dry = cover != 80
    urban = cover == 50
    report = {}
    for mask, key in [(dry, "land"), (urban, "builtUp")]:
        if np.any(mask):
            removed = (dsm - ground)[mask]
            report[key] = {
                "samples": int(mask.sum()),
                "dsmP05P95M": np.percentile(dsm[mask], [5, 95]).round(3).tolist(),
                "groundP05P95M": np.percentile(ground[mask], [5, 95]).round(3).tolist(),
                "loweringP50P95M": np.percentile(removed, [50, 95]).round(3).tolist(),
            }
    interior = np.lib.stride_tricks.sliding_window_view(np.pad(~dry, 2), (5, 5)).all(axis=(2, 3))
    if np.any(interior):
        report["waterInterior"] = {
            "samples": int(interior.sum()),
            "dsmP10P50P90M": np.percentile(dsm[interior], [10, 50, 90]).round(3).tolist(),
            "notes": "WorldCover water at least two grid cells inside its class boundary. "
                     "May include separate lakes. DSM water flattening has no known seasonal date."
        }
    return report


def attribution(metadata, urls):
    out = dict(metadata, source=urls[0])
    if len(urls) > 1:
        out["sourceTiles"] = urls
    return out


def river_profiles(cache, out, bounds, channels):
    """Survey the two longest OSM main stems at regular metric intervals."""
    from build_region import LocalENU

    with zipfile.ZipFile(channels) as archive:
        path = next(p for p in archive.namelist() if p.endswith("/channel.geojson"))
        lines = json.loads(archive.read(path))["features"]
    dsm, cover, edges, dem_urls, cover_urls = read_grids(cache, bounds)
    water = np.lib.stride_tricks.sliding_window_view(np.pad(cover == 80, 2), (5, 5)).all(axis=(2, 3))
    west, south, east, north = bounds
    enu = LocalENU((west + east)/2, (south + north)/2)
    scale = np.array([enu.m_per_lon, enu.m_per_lat])
    first = np.array([edges[0], edges[3]]) * 3600 + [0.5, -0.5]
    result = {
        "bounds": bounds, "verticalDatum": "EGM2008 orthometric", "spacingM": 250,
        "method": "Main OSM channel by length. At each station use GLO-30 posts within "
                  "100 m whose entire 5x5 WorldCover neighbourhood is open water. "
                  "Unobserved stations are skipped. Chainage from upstream end of the "
                  "cached OSM line. Hydrologically edited DSM, acquisition water stage "
                  "unknown. No live gauge, seasonal stage or bridge clearances inferred.",
        "attribution": [
            {"name": "© OpenStreetMap contributors", "license": "ODbL-1.0",
             "url": "https://www.openstreetmap.org/copyright",
             "source": "https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf"},
            attribution(DEM, dem_urls), attribution(COVER, cover_urls),
        ],
        "rivers": {},
    }
    for name in ("长江", "嘉陵江"):
        def chainage(f):
            xy = np.asarray(f["geometry"]["coordinates"]) * scale
            return np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
        line = max((f for f in lines if f["properties"]["name"] == name), key=lambda f: chainage(f)[-1])
        coords = np.asarray(line["geometry"]["coordinates"])
        dist = chainage(line)
        points = []
        for at in np.arange(0, dist[-1], result["spacingM"]):
            lon, lat = [np.interp(at, dist, v) for v in coords.T]
            if not (west <= lon <= east and south <= lat <= north):
                continue
            x, y = (np.array([lon, lat]) * 3600 - first) * [1, -1] + FILTER_PAD
            j, i = np.mgrid[round(y)-4:round(y)+5, round(x)-4:round(x)+5]
            radius = np.hypot((i-x)*scale[0], (j-y)*scale[1]) / 3600
            samples = dsm[j, i][(radius <= 100) & water[j, i]]
            if not samples.size:
                continue
            points.append({"chainageM": int(at), "lon": round(lon, 7), "lat": round(lat, 7),
                           "sampleCount": int(samples.size),
                           "dsmP10P50P90M": np.percentile(samples, [10, 50, 90]).round(3).tolist()})
        result["rivers"][name] = {"osmWayIds": line["properties"]["osmWayIds"], "stations": points}
        print(name, len(points), "stations")
    out.mkdir(parents=True, exist_ok=True)
    target = out / "river-profiles.json"
    with TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / target.name
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        path.replace(target)
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--district", help="Region slug or metro")
    mode.add_argument("--profiles", action="store_true", help="Sample Yangtze and Jialing channel levels")
    parser.add_argument("--channels", type=Path, default=CHANNELS)
    parser.add_argument("--bounds", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    parser.add_argument("--cache-dir", type=Path, default=CACHE)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()
    if args.district and not args.bounds:
        parser.error("--district requires --bounds W S E N")
    w, s, e, n = args.bounds or PROFILE_BOUNDS
    if not (106 <= w < e <= 107 and 29 <= s < n <= 31):
        parser.error("Use Chongqing bounds inside 106–107 E, 29–31 N")
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    if args.profiles:
        return river_profiles(args.cache_dir, args.out_dir or args.cache_dir,
                              args.bounds or PROFILE_BOUNDS, args.channels)
    base = Path("raw-sources/chongqing" if args.district == "metro" else "raw-sources")
    out = args.out_dir or base / args.district / "raster"
    out.mkdir(parents=True, exist_ok=True)
    dsm, cover, edges, dem_urls, cover_urls = read_grids(args.cache_dir, args.bounds)
    ground = estimate_ground(dsm, cover)
    sl = np.s_[FILTER_PAD:-FILTER_PAD, FILTER_PAD:-FILTER_PAD]
    dsm, ground, cover = dsm[sl], ground[sl], cover[sl]
    dem = attribution(DEM, dem_urls)
    lc = attribution(COVER, cover_urls)
    meta = {"bounds": args.bounds, "sampleBounds": edges, "width": dsm.shape[1],
            "height": dsm.shape[0], "pixelRegistration": "center", "stepArcsec": 1}
    # Restrict statistics to sample centres in the requested envelope.
    xx = edges[0] + (np.arange(meta["width"]) + .5) / 3600
    yy = edges[3] - (np.arange(meta["height"]) + .5) / 3600
    core = np.ix_((yy >= s-1e-9) & (yy <= n+1e-9), (xx >= w-1e-9) & (xx <= e+1e-9))
    report = stats(dsm[core], ground[core], cover[core])
    with (out / ".write.lock").open("a") as lock, TemporaryDirectory(dir=out) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, array, source in [("dem", dsm, dem), ("landcover", cover, lc), ("ground", ground, dem)]:
            payload = dict(meta, attribution=source)
            if name != "landcover":
                array = array.astype(float).round(4)
                payload["verticalDatum"] = "EGM2008 orthometric"
                payload["stats"] = {"minM": float(array.min()), "maxM": float(array.max())}
            if name == "ground":
                payload["method"] = ("Approximate urban ground from GLO-30 DSM. Opposite-pair slope "
                                     "predictions within 6 cells, built-up lower fifth, 2 local smoothing "
                                     "passes, excluding open water. Vegetation and roofs can remain.")
                payload["observations"] = report
            payload["values"] = array.ravel().tolist()
            file = Path(tmp) / f"{name}.json"
            file.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                            + "\n", encoding="utf-8")
            file.replace(out / file.name)
            print(out / file.name, array.shape[::-1], payload.get("stats", ""))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
