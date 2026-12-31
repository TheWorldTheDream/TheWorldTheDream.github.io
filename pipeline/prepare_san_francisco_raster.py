#!/usr/bin/env python3
"""Cache native USGS 3DEP 1 m bare-earth blocks and prepare aligned SF rasters.

Requires numpy, rasterio. Run at repository root:
python3 pipeline/prepare_san_francisco_raster.py --district civic-plaza
Use --district all to include the north landing of the Golden Gate Bridge.
For independent 2023 roof and façade checks, install laspy[lazrs] and add
--lidar-support. This writes optional, sparse EPT samples under planning/.
Elevations are NAVD88 metres. DEM is already bare earth, so there is no DSM
height signal to infer buildings from. Never interpret open water as bathymetry.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import itertools
import json
import math
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np
import rasterio
from rasterio.warp import transform
from rasterio.windows import Window


RAW = Path("raw-sources/san-francisco")
AREAS = {
    "civic-plaza": (-122.4214, 37.778, -122.4149, 37.7818),
    "pier-39": (-122.414, 37.807, -122.408, 37.812),
    "ferry-building": (-122.3995, 37.792, -122.388, 37.7986),
    "golden-gate-south": (-122.481, 37.805, -122.4704, 37.812),
    "golden-gate-bridge": (-122.486, 37.804, -122.466, 37.835),
    "salesforce-transbay": (-122.3995, 37.785, -122.392, 37.792),
    "transamerica": (-122.4055, 37.792, -122.3995, 37.7963),
    "lombard-street": (-122.41975, 37.8012, -122.418, 37.8032),
    "montgomery-market": (-122.4055, 37.7875, -122.3995, 37.792),
    "yerba-buena": (-122.4065, 37.7807, -122.3995, 37.7875),
    "rincon-hill": (-122.392, 37.785, -122.389, 37.791),
    "union-square": (-122.4119, 37.7844, -122.4065, 37.79),
    "market-van-ness": (-122.4202, 37.773, -122.4164, 37.778),
    "russian-hill": (-122.4137, 37.798, -122.4124, 37.7994),
    "metro": (-122.49, 37.735, -122.38, 37.835),
}
WATER = 0.969
# x and y steps are approximately 1.02 m at San Francisco.
DX, DY = 86400, 108000
BLOCK = 512
BASE = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/"
PRIMARY = "CA_SanFrancisco_B23"
NORTH = "CA_NoCal_Wildfires_B5b_QL1_2018"
SOUTH = "CA_NoCAL_Wildfires_B5b_2018"
FILL_URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/n38w123/USGS_13_n38w123.tif"
COVER_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36W123_Map.tif"
EPT = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23"
# Includes neighbouring ground for the camera and the full Transit Center.
# The finer Salesforce sample narrows to the tower group at Mission Street.
SUPPORT = {
    "salesforce-transbay": [
        ("salesforce", (-122.400, 37.786, -122.3915, 37.7925), 5),
        ("salesforce-L6", (-122.3995, 37.7876, -122.39365, 37.79155), 6),
    ],
    "transamerica": [("transamerica", (-122.407, 37.790, -122.399, 37.7998), 5)],
    "lombard-street": [("lombard-L6", (-122.420, 37.8009, -122.4167, 37.8037), 6)],
}
for _area in ("montgomery-market", "yerba-buena", "rincon-hill", "union-square",
              "market-van-ness", "russian-hill", "ferry-building", "salesforce-transbay"):
    _w, _s, _e, _n = AREAS[_area]
    SUPPORT.setdefault(_area, []).append(
        (_area, (_w-.00075, _s-.00075, _e+.00075, _n+.00075), 5))
SUPPORT["russian-hill"].append(("russian-hill-L6", (-122.414, 37.7981, -122.4125, 37.7992), 6))


def source_url(project, col, row):
    prefix = "1M_10" if project == PRIMARY else "1m"
    return f"{BASE}{project}/TIFF/USGS_{prefix}_x{col}y{row}_{project}.tif"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cache_ept(key, path):
    """Cache each immutable EPT input atomically across concurrent districts."""
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not path.exists():
            with TemporaryDirectory(dir=path.parent) as tmp:
                stage = Path(tmp) / path.name
                for attempt in range(3):
                    try:
                        with urlopen(f"{EPT}/{key}", timeout=90) as src, stage.open("wb") as out:
                            shutil.copyfileobj(src, out)
                        break
                    except OSError:
                        if attempt == 2:
                            raise
                stage.replace(path)
        return path


def lidar_support(name, bounds, last_level, jobs):
    """Clip selected EPT levels only, keeping classification and raw Z.

    This is a separate visual cross-check. Class 1 can include trees and
    equipment as well as roofs. Never substitute it for the ground raster.
    Only the root EPT hierarchy is read. Level 6 entries marked -1 identify
    subtrees whose own top LAZ node is sampled, omitting finer descendants.
    """
    import laspy
    folder = RAW / "planning/elevation-core-ept"
    folder.mkdir(parents=True, exist_ok=True)
    manifest = _cache_ept("ept.json", folder / "ept.json")
    root = _cache_ept("ept-hierarchy/0-0-0-0.json", folder / "hierarchy.json")
    metadata = json.loads(manifest.read_bytes())
    index = json.loads(root.read_bytes())
    if (metadata["srs"]["horizontal"] != "3857" or metadata["dataType"] != "laszip"
            or metadata["bounds"] != [-13638427, 4536043, -10345, -13617317, 4557153, 10765]
            or not 2 <= last_level <= 6):
        raise ValueError("Unexpected B23 EPT grid or requested level")
    w, s, e, n = bounds
    x, y = transform("EPSG:4326", "EPSG:3857", [w, e], [s, n])
    xyz = np.column_stack([x, y, [0, 360]]) - metadata["bounds"][:3]
    keys = []
    levels = range(2, last_level + 1)
    for level in levels:
        lo, hi = np.floor(xyz / (21110 / 2**level)).astype(int)
        for i, j, k in itertools.product(*(range(a, b+1) for a, b in zip(lo, hi))):
            key = f"{level}-{i}-{j}-{k}"
            if index.get(key):
                keys.append(key + ".laz")
    nodes, points = {}, []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for file in pool.map(lambda f: _cache_ept("ept-data/" + f, folder / f), keys):
            las = laspy.read(file)
            lon = np.degrees(np.asarray(las.x) / 6378137)
            lat = np.degrees(np.arctan(np.sinh(np.asarray(las.y) / 6378137)))
            z, c = np.asarray(las.z), np.asarray(las.classification)
            keep = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
            points.append((lon[keep], lat[keep], z[keep], c[keep]))
            nodes[file.name] = dict(sha256=sha(file), points=int(keep.sum()),
                                    classes=np.unique(c[keep]).astype(int).tolist())
    x, y, z, c = [np.concatenate(rows) for rows in zip(*points)]
    if not len(z) or not np.isfinite(z).all():
        raise ValueError(f"{name}: empty or invalid EPT sample")
    with TemporaryDirectory(dir=folder) as tmp:
        arrays = Path(tmp) / f"{name}.npz"
        record = Path(tmp) / f"{name}.json"
        np.savez(arrays, x=x, y=y, z=z, c=c.astype("uint8"))
        description = dict(source=EPT + "/ept.json", license="USGS public domain",
                           bounds=bounds, levels=list(levels), manifestSha256=sha(manifest),
                           hierarchySha256=sha(root), sourceNodes=nodes, outputSha256=sha(arrays),
                           geometry="WGS84 longitude x, latitude y, NAVD88 metres z, LAS classification c. "
                                    "Sparse USGS 3DEP B23 returns. Exclude noise classes 7 and 18. "
                                    "Class 1 returns alone cannot establish building height.")
        record.write_text(json.dumps(description, indent=2) + "\n", encoding="utf-8")
        for path in (arrays, record):
            path.replace(folder / path.name)
        print(folder / arrays.name, len(z), "points", flush=True)


def cache_block(task):
    url, c, r, cache = task
    name = f"{Path(url).stem}-{c}-{r}"
    file = cache / (name + ".npy")
    with file.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        digest = file.with_suffix(".sha256")
        if file.is_file() and digest.is_file() and sha(file) == digest.read_text().strip():
            return file
        for attempt in range(3):
            try:
                with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="2",
                                  CPL_VSIL_CURL_NON_CACHED=url if attempt else "",
                                  GDAL_HTTP_TIMEOUT="160", GDAL_HTTP_RETRY_DELAY="1"), rasterio.open(url) as src:
                    if src.shape != (10012, 10012) or src.res != (1, 1) or src.crs.to_epsg() != 26910:
                        raise ValueError(f"Unexpected USGS georeferencing: {url}")
                    data = src.read(1, window=Window(c, r, BLOCK, BLOCK), masked=True).filled(np.nan)
                break
            except rasterio.errors.RasterioIOError:
                if attempt == 2:
                    raise
        with TemporaryDirectory(dir=cache) as tmp:
            part = Path(tmp) / file.name
            np.save(part, data, allow_pickle=False)
            digest.write_text(sha(part) + "\n", encoding="utf-8")
            part.replace(file)
        return file


def target(bounds, step=1):
    w, s, e, n = bounds
    # Integer indices on one scene-wide WGS84 lattice with a 3-cell overlap.
    x0, x1 = math.floor(w*DX/step)-3, math.ceil(e*DX/step)+4
    y0, y1 = math.floor(-n*DY/step)-3, math.ceil(-s*DY/step)+4
    edges = [(x0-.5)*step/DX, -(y1-.5)*step/DY, (x1-.5)*step/DX, -(y0-.5)*step/DY]
    x, y = np.arange(x0, x1)*step/DX, -np.arange(y0, y1)*step/DY
    east, north = transform("EPSG:4326", "EPSG:26910", [x[0],x[0],x[-1],x[-1]], [y[0],y[-1],y[0],y[-1]])
    utm = (math.floor(min(east))-2, math.floor(min(north))-2,
           math.ceil(max(east))+2, math.ceil(max(north))+2)
    return x, y, edges, utm


def read_native(box, cache, jobs):
    """Discard the 6 m duplicate edge on all USGS tiles and fill only nodata."""
    west, south, east, north = box
    data = np.full((north-south, east-west), np.nan, dtype=np.float32)
    sources, checksums = [], {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for project in (PRIMARY, NORTH, SOUTH):
            tasks = []
            for col in range(west//10000, (east-1)//10000+1):
                for row in range(south//10000+1, (north-1)//10000+2):
                    if project == NORTH and row != 419:
                        continue
                    left, top = col*10000-6, row*10000+6
                    c0, c1 = max(6, west-left), min(10006, east-left)
                    r0, r1 = max(6, top-north), min(10006, top-south)
                    url = source_url(project, col, row)
                    for c in range(c0//BLOCK*BLOCK, c1, BLOCK):
                        for r in range(r0//BLOCK*BLOCK, r1, BLOCK):
                            i, j = max(c,c0), max(r,r0)
                            k, l = min(c+BLOCK,c1), min(r+BLOCK,r1)
                            dest = data[north-top+j:north-top+l, left-west+i:left-west+k]
                            if np.isnan(dest).any():
                                tasks.append(((url,c,r,cache), dest, np.s_[j-r:l-r,i-c:k-c]))
            for (request, dst, sl), file in zip(tasks, pool.map(cache_block, [t[0] for t in tasks])):
                values = np.load(file, allow_pickle=False)[sl]
                valid = np.isnan(dst) & np.isfinite(values)
                if valid.any():
                    if request[0] not in sources:
                        sources.append(request[0])
                    dst[valid] = values[valid]
                checksums[file.name] = sha(file)
            if np.isfinite(data).all():
                break
    return data, sources, checksums


def sample_native(native, box, x, y):
    """Bilinear sampling at fixed global centres. Project in strips, without tile-dependent warps."""
    out = np.empty((len(y), len(x)), dtype=np.float32)
    for first in range(0, len(y), 64):
        xx, yy = np.meshgrid(x, y[first:first+64])
        lon, lat = transform("EPSG:4326", "EPSG:26910", xx.ravel(), yy.ravel())
        i, j = np.asarray(lon)-box[0]-.5, box[3]-np.asarray(lat)-.5
        col, row = i.astype(int), j.astype(int)
        a, b = i-col, j-row
        interp = ((1-a)*(1-b)*native[row,col] + a*(1-b)*native[row,col+1]
                  + (1-a)*b*native[row+1,col] + a*b*native[row+1,col+1])
        out[first:first+len(xx)] = interp.reshape(xx.shape)
    return out


def ancillary(cache, url):
    """One fixed native window per product, shared across pilot and city meshes."""
    cover = url == COVER_URL
    path = cache / (Path(url).stem + (".npy" if cover else ".npz"))
    digest = path.with_suffix(".sha256")
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists() and digest.exists() and digest.read_text().strip() == sha(path):
            return path
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3",
                          GDAL_HTTP_TIMEOUT="180"), rasterio.open(url) as src, TemporaryDirectory(dir=cache) as tmp:
            part = Path(tmp) / path.name
            if cover:
                np.save(part, src.read(1, window=Window(5900,13800,1600,1500)))
            else:
                window = src.window(-122.501, 37.734, -122.379, 37.841)
                arr = src.read(1, window=window, masked=True).astype(float).filled(np.nan)
                np.savez(part, arr=arr, bounds=src.window_bounds(window))
            digest.write_text(sha(part)+"\n", encoding="utf-8")
            part.replace(path)
    return path


def fill_gaps(dem, x, y, cache, sources, hashes):
    """The 1 m project coverage terminates over open water."""
    i, j = np.where(~np.isfinite(dem))
    if not len(i):
        return
    p = ancillary(cache, FILL_URL)
    with np.load(p) as f:
        w, s, e, n = f["bounds"]
        a = f["arr"]
        cols = np.floor((x[j]-w)/(e-w)*a.shape[1]).astype(int)
        rows = np.floor((n-y[i])/(n-s)*a.shape[0]).astype(int)
        if min(cols.min(),rows.min()) < 0 or cols.max()>=a.shape[1] or rows.max()>=a.shape[0]:
            raise ValueError("Insufficient USGS 1/3 arc-second window")
        dem[i,j] = a[rows,cols]
    sources.append(FILL_URL)
    hashes[p.name] = sha(p)
    print("USGS 1/3 arcsec fallback cells:",len(i),float(dem[i,j].min()),float(dem[i,j].max()))


def piers(dem, edges, path, step):
    """Keep measured terrain. Lift only unresolved water-level cells on OSM piers."""
    from rasterio.features import rasterize
    ground = dem.copy()
    if not path.exists():
        return ground, []
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    if not features:
        return ground, []
    shapes = [(f["geometry"], i+1) for i, f in enumerate(features)]
    # Use the pilot's one-metre pier footprint even on the coarser city
    # grid. Otherwise all_touched would inflate deck outlines by ~2 m.
    mask = np.zeros(dem.shape, dtype=np.uint16)
    origin = rasterio.Affine.translation(edges[0]+(step-1)/(2*DX), edges[3]-(step-1)/(2*DY))
    fine = origin * rasterio.Affine.scale(1/DX, -1/DY)
    for row in range(0, len(mask), 128):
        strip = mask[row:row+128]
        fine_shape = tuple((n-1)*step+1 for n in strip.shape)
        transform = fine * rasterio.Affine.translation(0, row*step)
        strip[:] = rasterize(shapes, out_shape=fine_shape, dtype="uint16",
                             transform=transform, all_touched=True)[::step, ::step]
    notes = []
    for i, feature in enumerate(features):
        selection = mask == i+1
        missing = selection & (dem <= WATER+0.15)
        if not missing.any():
            continue
        tags = feature["properties"]
        if tags.get("floating") == "yes":
            height = WATER + 0.75
            method = "estimated floating freeboard"
        else:
            # Fixed regional priors from the B23 waterfront samples. Do not
            # recompute from an arbitrarily cropped piece of a pier at a tile edge.
            lon = feature["geometry"]["coordinates"]
            while isinstance(lon[0], list):
                lon = lon[0]
            height = 3.5 if lon[0] < -122.40 else 3.2
            method = "estimated fixed deck from B23 waterfront"
        ground[missing] = height
        notes.append({"id": feature["id"], "method": method, "heightM": height,
                      "cells": int(missing.sum())})
    return ground, notes


def write_grids(slug, bounds, jobs):
    out = RAW / slug / "raster"
    out.mkdir(parents=True, exist_ok=True)
    cache = RAW / "raster"
    cache.mkdir(parents=True, exist_ok=True)
    step = 5 if slug == "metro" else 1
    # Full outlines of centroid-selected parcels can cross a narrow block.
    # Include the entire western façade of 899 Green on its actual slope.
    sample_area = bounds
    if slug == "russian-hill":
        w, s, e, n = bounds
        sample_area = (w-.00045, s-.00036, e+.00045, n+.00036)
    x, y, edges, box = target(sample_area, step=step)
    values, sources, hashes = read_native(box, cache, jobs)
    dem = sample_native(values, box, x, y)
    del values
    fill_gaps(dem, x, y, cache, sources, hashes)
    if not np.isfinite(dem).all():
        raise ValueError(f"{slug}: {np.isnan(dem).sum()} missing USGS elevations")
    osm = RAW / ("metro" if slug == "golden-gate-bridge" else slug) / "osm/piers.geojson"
    if not osm.is_file():
        raise FileNotFoundError(f"Build the OSM pier extract before preparing the terrain: {osm}")
    ground, adjustments = piers(dem, edges, osm, step)
    credit = {
        "name": "USGS 3D Elevation Program (3DEP) 1 m bare-earth DEM",
        "url": "https://www.usgs.gov/3d-elevation-program",
        "license": "Public Domain (USGS)", "source": sources[0], "sourceTiles": sources,
        "notes": "NAD83 UTM zone 10N to WGS84. NAVD88 metres. CA_SanFrancisco_B23 first, "
                 "2018 USGS lidar and 1/3 arc-second 3DEP only for gaps. Bare earth, no building height inference. "
                 "Open-water pixels are not measured depth.",
    }
    meta = {"bounds": bounds, "sampleBounds": edges, "width": len(x), "height": len(y),
            "verticalDatum": "NAVD88 orthometric", "pixelRegistration": "center",
            "attribution": credit}
    with (out / ".write.lock").open("a") as lock, TemporaryDirectory(dir=out) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, a in [("dem",dem),("ground",ground)]:
            rounded = a.astype(float).round(4)
            payload = dict(meta, stats={"minM": float(rounded.min()), "maxM": float(rounded.max())})
            if name == "ground":
                payload["method"] = ("USGS bare earth. Preserve observed deck elevations. Only unresolved "
                                     "OSM pier cells have estimated deck heights. See pierAdjustments.")
                payload["pierAdjustments"] = adjustments
            payload["values"] = rounded.ravel().tolist()
            file = Path(tmp) / f"{name}.json"
            file.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False)+"\n",encoding="utf-8")
            file.replace(out / file.name)
            print(out/file.name, a.shape[::-1], payload["stats"], flush=True)
        cover_file = ancillary(cache, COVER_URL)
        hashes[cover_file.name] = sha(cover_file)
        landcover = np.load(cover_file, allow_pickle=False)
        ix = np.floor((x+123)*12000 + 1e-8).astype(int)-5900
        iy = np.floor((39-y)*12000 + 1e-8).astype(int)-13800
        labels = landcover[np.ix_(iy,ix)]
        if labels.min() == 0:
            raise ValueError("Missing WorldCover labels")
        payload = {k:v for k,v in meta.items() if k not in ("attribution","verticalDatum")}
        payload.update(attribution={"name": "ESA WorldCover 2021 v200 (Zanaga et al., 2022)",
                                    "license":"CC-BY-4.0", "source":COVER_URL,
                                    "url":"https://doi.org/10.5281/zenodo.7254221",
                                    "notes":"© ESA WorldCover project 2021. Nearest original 10 m class at each grid post."},
                       values=labels.ravel().tolist())
        file = Path(tmp)/"landcover.json"
        file.write_text(json.dumps(payload, separators=(",", ":"))+"\n",encoding="utf-8")
        file.replace(out/file.name)
        record = {"nativeBlockSha256": hashes, "outputs": {f:sha(out/f) for f in ("dem.json","ground.json","landcover.json")}}
        if osm.exists():
            record["piersSha256"] = sha(osm)
        (out/"sources.json").write_text(json.dumps(record, indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--district", required=True, choices=[*AREAS, "all"])
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--lidar-support", action="store_true",
                        help="Also clip the downtown and Lombard Street EPT samples where defined.")
    args = parser.parse_args()
    for slug in (AREAS if args.district == "all" else [args.district]):
        write_grids(slug, AREAS[slug], args.jobs)
        if args.lidar_support:
            for sample in SUPPORT.get(slug, ()):
                lidar_support(*sample, jobs=args.jobs)
