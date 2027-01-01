#!/usr/bin/env python3
"""Extend Shanghai's archived, shared DSM/ground/WorldCover grid to Hongqiao.

Retain every old pixel centre and value, and join its west edge to fresh
open-data coverage by a short transition. Use the detailed airport's current
local ground grid, including any separately documented aerodrome grading.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import rasterio

from prepare_pudong_raster import COVER, DEM, estimate_ground
from prepare_shanghai_metro_raster import FEATHER_M, bilinear, read_layers
from prepare_shanghai_raster import cache_tile

BASE = Path('raw-sources/shanghai/metro/raster')
AIRPORT = Path('raw-sources/shanghai/hongqiao-airport/raster/ground.json')
OUT = Path('raw-sources/shanghai/metro-hongqiao/raster')
CACHE = Path('raw-sources/shanghai/raster')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grid(data):
    return np.asarray(data['values'], dtype=np.float64).reshape(data['height'], data['width'])


def smoothstep(x):
    t = np.clip(x, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def west_bounds(base, wanted_west):
    west, south, east, north = base['bounds']
    pitch = (east - west) / base['width']
    extra_cols = math.ceil((west - wanted_west) / pitch)
    if extra_cols <= 0:
        raise ValueError('The new bounding box must extend west of the old one')
    return (west - extra_cols * pitch, south, east, north), extra_cols


def blend_airport(ground, bounds, airport):
    west, south, east, north = bounds
    aw, as_, ae, an = airport['bounds']
    sample_bounds = airport.get('sampleBounds', airport['bounds'])
    sw, ss, se, sn = sample_bounds
    rows, cols = ground.shape
    lon = west + (np.arange(cols) + .5) * (east - west) / cols
    lat = north - (np.arange(rows) + .5) * (north - south) / rows
    dx = np.minimum(lon - aw, ae - lon) * 95290
    dy = np.minimum(lat - as_, an - lat) * 110860
    area = np.ix_(dy > -FEATHER_M, dx > -FEATHER_M)
    j, i = area
    samples = bilinear(grid(airport), (lon[i] - sw) / (se - sw), (sn - lat[j]) / (sn - ss))
    alpha = smoothstep(1.0 + np.minimum(dx[i], dy[j]) / FEATHER_M)
    ground[area] = ground[area] * (1.0 - alpha) + samples * alpha
    return int(np.count_nonzero(alpha > 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-raster', type=Path, default=BASE)
    parser.add_argument('--airport-ground', type=Path, default=AIRPORT)
    parser.add_argument('--cache-dir', type=Path, default=CACHE)
    parser.add_argument('--out-dir', type=Path, default=OUT)
    parser.add_argument('--west', type=float, default=121.304)
    args = parser.parse_args()
    old = {name: read(args.base_raster / f'{name}.json') for name in ('dem', 'ground', 'landcover')}
    airport = read(args.airport_ground)
    bounds, extra_cols = west_bounds(old['ground'], args.west)
    expected = (old['ground']['height'], old['ground']['width'] + extra_cols)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', GDAL_HTTP_MAX_RETRY='3'):
        dsm, cover = read_layers(bounds, cache_tile(args.cache_dir, DEM), cache_tile(args.cache_dir, COVER))
    if dsm.shape != expected or cover.shape != expected:
        raise ValueError(f'Native grid no longer aligns to the archived east sector: {dsm.shape}, expected {expected}')
    ground = estimate_ground(dsm, cover).astype(np.float64)
    # Archive preservation is exact at old pixel centres. Only the new west
    # sector interpolates towards the old outer edge, avoiding a hard step.
    distance = (extra_cols - np.arange(extra_cols) - 1) * (bounds[2] - bounds[0]) / expected[1] * 95290
    alpha = 1.0 - smoothstep(distance / FEATHER_M)
    old_edge = grid(old['ground'])[:, :1]
    ground[:, :extra_cols] = ground[:, :extra_cols] * (1.0 - alpha) + old_edge * alpha
    for name, array in [('dem', dsm), ('landcover', cover), ('ground', ground)]:
        array[:, extra_cols:] = grid(old[name])
    blended = blend_airport(ground, bounds, airport)
    if not np.array_equal(ground[:, extra_cols:], grid(old['ground'])):
        raise ValueError('Airport transition unexpectedly modified the archived east sector')
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, array, source in [('dem', dsm, DEM), ('ground', ground, DEM), ('landcover', cover, COVER)]:
        payload = {'bounds': list(bounds), 'sampleBounds': list(bounds), 'width': expected[1], 'height': expected[0], 'attribution': source}
        if name == 'ground':
            payload['processing'] = {
                'method': 'Extend the original co-registered central Shanghai grid at its exact spacing. Use the original DEM-derived terrain estimate in the new west sector, feather the join over 200m, and blend the airport district ground on its rectangular core and 200m apron.',
                'archivedEastBounds': old['ground']['bounds'],
                'archivedEastSha256': {k: sha256(args.base_raster / f'{k}.json') for k in old},
                'archivedGroundPixelCentresPreserved': old['ground']['width'] * old['ground']['height'],
                'newWestColumns': extra_cols,
                'airportGroundBounds': airport['bounds'],
                'airportGroundSha256': sha256(args.airport_ground),
                'airportGroundProcessing': airport.get('processing'),
                'airportTransitionPixels': blended,
                'transitionM': FEATHER_M,
            }
        if name != 'landcover':
            array = array.astype(float).round(4)
            payload['stats'] = {'minM': float(array.min()), 'maxM': float(array.max())}
        payload['values'] = array.ravel().tolist()
        path = args.out_dir / f'{name}.json'
        path.write_text(json.dumps(payload, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
        print(path, expected[::-1], payload.get('stats', ''), flush=True)


if __name__ == '__main__':
    main()
