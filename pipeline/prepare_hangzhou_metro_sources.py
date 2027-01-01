#!/usr/bin/env python3
"""Prepare reproducible OSM and terrain inputs for the continuous Hangzhou scene.

The declared rectangle covers all of Yuhang, Xiaoshan and Xihu, and the parts
of the other seven district extracts that fall inside it. It is not the full
administrative extent of Hangzhou. No overview feature cap is used.
"""
import argparse
import gzip
import hashlib
import json
import math
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from build_region import (LocalENU, RasterGrid, _iter_polygons,
                          compute_bare_ground, compute_water_elevation_field,
                          iter_building_footprints)
from building_footprints import BuildingIndex, polygon_key
from prepare_hangzhou_4districts import (row_to_geom, sample_terrarium_grid,
                                       build_wide_landcover, save_raster_json)
from city_builder_common import _ensure_terrarium_tile
from district_terrain_sources import terrarium_entry

SOURCE = Path.home() / 'Downloads/cn-drive-lab/maps/hangzhou'
OUT = Path('raw-sources/hangzhou/metro')
CITY = Path('asia/china/zhejiang/hangzhou')
BOUNDS = [119.67, 29.84, 120.70, 30.57]
DISTRICTS = {'330102': 'shangcheng', '330105': 'gongshu', '330106': 'xihu',
             '330108': 'binjiang', '330109': 'xiaoshan', '330110': 'yuhang',
             '330111': 'fuyang', '330112': 'linan', '330113': 'linping', '330114': 'qiantang'}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def centre(poly):
    ring = poly[0][:-1]
    return tuple(sum(float(p[k]) for p in ring)/len(ring) for k in (0, 1))


class SceneIndex(BuildingIndex):
    """Apply existing inspected building aliases, without district border removal."""
    def __init__(self, rows):
        super().__init__(CITY/'metro/landmarks/registry.json', rows)
        for slug in ('binjiang', 'shangcheng', 'xiaoshan', 'xihu'):
            regional = BuildingIndex(CITY/slug/'landmarks/registry.json', rows)
            self.aliases.update(regional.aliases)
            self.members.update(regional.members)
        self.neighbour = {}


def prepare_osm(source, out, bounds):
    meta = json.loads((source/'index.json').read_text())
    union = {k: {} for k in ('building', 'road', 'water', 'channel')}
    memberships = defaultdict(set)
    district_counts, source_hashes = {}, {}
    repeated = Counter()
    for code, slug in DISTRICTS.items():
        path = source/f'detail/{code}.ndjson.gz'
        source_hashes[code] = sha(path)
        counts = Counter()
        for row in map(json.loads, gzip.open(path, 'rt')):
            kind = row.get('k')
            if kind not in union:
                continue
            geom = row_to_geom(row)
            if not geom:
                continue
            sid = str(row['id'])
            otype = 'relation' if sid.startswith('r') else 'way'
            oid = int(sid.lstrip('wrn'))
            key = f'{otype}/{oid}'
            counts[kind] += 1
            feature = {'type': 'Feature', 'id': f'{kind}:{key}',
                       'properties': {'kind': kind, 'osm_type': otype, 'osm_id': oid, **(row.get('t') or {})},
                       'geometry': geom}
            old = union[kind].get(key)
            if old is not None:
                if old != feature:
                    raise ValueError(f'Conflicting cross-district copies: {kind}:{key}')
                repeated[kind] += 1
            else:
                union[kind][key] = feature
            if kind == 'building':
                memberships[key].add(slug)
        district_counts[slug] = dict(counts)
    # Split disconnected shells without inventing extra independent source IDs.
    parts = []
    for key, f in union['building'].items():
        for i, poly in enumerate(_iter_polygons(f['geometry'])):
            if not poly or len(poly[0]) < 4:
                continue
            x, y = centre(poly)
            parts.append({**f, 'properties': {**f['properties'], 'centroidLon': x, 'centroidLat': y,
                          'sourceDistricts': sorted(memberships[key]), 'sourcePolygonPart': i},
                          'geometry': {'type': 'Polygon', 'coordinates': poly}})
    enu = LocalENU((bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2)
    idx = SceneIndex(parts)
    accepted = list(iter_building_footprints(parts, enu, bounds, idx, {}, {}, set(), [], True))
    identities = {(p[0]['osm_type'], p[0]['osm_id'], p[0]['sourcePolygonPart']) for p in accepted}
    accepted_features = [f for f in parts if (f['properties']['osm_type'], f['properties']['osm_id'],
                         f['properties']['sourcePolygonPart']) in identities]
    # Compiler rejected records remain in the audit; source footprints are never
    # randomly sampled or capped to satisfy package or refinement budgets.
    exclusions = []
    for f in parts:
        p = f['properties']
        key = p['osm_type'], p['osm_id'], p['sourcePolygonPart']
        if key in identities:
            continue
        x, y = p['centroidLon'], p['centroidLat']
        if not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]):
            reason = 'outside-declared-scene-bounds'
        elif p.get('location') == 'underground' or p.get('building') == 'underground':
            reason = 'explicit-underground'
        elif str(p.get('layer', '0')).startswith('-') or str(p.get('level', '0')).startswith('-') or p.get('tunnel') in ('yes', 'true'):
            reason = 'subsurface-layer-or-tunnel'
        elif any(str(row[0]).endswith(str(p['osm_id'])) for row in idx.duplicates):
            reason = 'reviewed-duplicate-or-relation-member'
        elif p.get('building') in ('train_station', 'transportation'):
            reason = 'unverified-transport-surface-or-small-outline'
        else:
            reason = 'below-18m2-or-degenerate-outline'
        exclusions.append({'osm': f"{p['osm_type']}/{p['osm_id']}", 'part': p['sourcePolygonPart'],
                           'centroid': [x, y], 'reason': reason, 'sourceDistricts': p['sourceDistricts']})
    layers = {k: list(v.values()) for k, v in union.items()}
    layers['building'] = accepted_features
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out/'osm.zip', 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for layer, features in layers.items():
            payload = {'type': 'FeatureCollection', 'timestamp': meta['source']['timestamp'],
                       'attribution': '© OpenStreetMap contributors', 'license': 'ODbL-1.0', 'features': features}
            z.writestr(f'hangzhou/{layer}.geojson', json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
    report = {'schemaVersion': 'theworld.hangzhou-source-audit/v1', 'bounds': bounds,
              'source': meta['source'], 'inputSha256': source_hashes,
              'sourceScope': 'All ten OSM district extracts; retained scene centroids limited to the declared rectangle.',
              'sourceDistrictMemberships': district_counts,
              'uniqueSourceFeatures': {k: len(v) for k, v in union.items()},
              'repeatedDistrictMembershipsRemoved': dict(repeated),
              'uniqueSourceBuildingPolygonParts': len(parts),
              'retainedBuildingPolygonParts': len(accepted_features),
              'retainedUniqueSourceBuildingIds': len({(f['properties']['osm_type'], f['properties']['osm_id']) for f in accepted_features}),
              'filter': {'compiler': 'pipeline/build_region.py:iter_building_footprints', 'minimumBuildingAreaM2': 18,
                         'overviewCap': None, 'randomSampling': False},
              'exclusionCounts': dict(Counter(e['reason'] for e in exclusions)),
              'reviewedDuplicateRecords': idx.duplicates,
              'exclusions': exclusions,
              'osmZipSha256': sha(out/'osm.zip')}
    save(out/'source-audit.json', report)
    detailed = {}
    scene_keys = {(f['properties']['osm_type'], f['properties']['osm_id'],
                   f['properties']['centroidLon'], f['properties']['centroidLat'])
                  for f in accepted_features}
    canonical_polygons = defaultdict(list)
    for f in accepted_features:
        p = f['properties']
        canonical_polygons[polygon_key(f['geometry']['coordinates'])].append(
            (p['osm_type'], p['osm_id'], p['centroidLon'], p['centroidLat']))
    for slug in ('binjiang', 'shangcheng', 'xiaoshan', 'xihu'):
        folder = CITY/slug
        manifest = json.loads((folder/'manifest.json').read_text())
        with zipfile.ZipFile(Path('raw-sources/hangzhou')/slug/'osm.zip') as archive:
            name = next(n for n in archive.namelist() if n.endswith('/building.geojson'))
            rows = json.loads(archive.read(name))['features']
        styles = json.loads((folder/'building/references/style-overrides.json').read_text())['overrides']
        config = json.loads((Path('raw-sources/hangzhou')/slug/'region-config.json').read_text())
        origin = manifest['origin']
        eligible = list(iter_building_footprints(rows, LocalENU(origin['lon'], origin['lat']),
                            manifest['bounds'], BuildingIndex(folder/'landmarks/registry.json', rows),
                            styles, config, set(), [], True))
        keys = [(r[0]['osm_type'], r[0]['osm_id'], r[7], r[8]) for r in eligible]
        if len(keys) != manifest['stats']['buildingsCount']:
            raise ValueError(f'{slug}: detailed source inventory differs from its existing manifest')
        canonical_keys, aliases = [], []
        for key, record in zip(keys, eligible):
            if key in scene_keys:
                canonical_keys.append(key)
            else:
                # A relation from an adjacent source may own the exact same
                # shell as an existing detailed way. Record, rather than drop,
                # that ownership transfer explicitly.
                candidates = [k for k in canonical_polygons[polygon_key([record[6]])]
                              if k[2:] == key[2:]]
                if len(candidates) == 1:
                    canonical_keys.append(candidates[0])
                    aliases.append({'detailedKey': key, 'sceneKey': candidates[0]})
                else:
                    canonical_keys.append(key)
        detailed[slug] = {'bounds': manifest['bounds'], 'buildingsCount': len(keys),
                          'keys': keys, 'canonicalKeys': canonical_keys, 'ownershipAliases': aliases,
                          'absentFromScene': [k for k in canonical_keys if k not in scene_keys]}
    save(out/'detailed-ownership-keys.json', detailed)
    print(json.dumps({k: report[k] for k in ('uniqueSourceFeatures', 'retainedBuildingPolygonParts', 'exclusionCounts')}, ensure_ascii=False), flush=True)
    return report


def prepare_raster(source, out, bounds, width, height):
    # Fetch only missing public-domain terrain tiles; all requests use the same
    # task cache as district production and retain the original PNG bytes.
    w, s, e, n = bounds
    scale = 2**13
    def ty(lat):
        return int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*scale)
    tiles = [(13, x, y) for x in range(int((w+180)/360*scale)-1, int((e+180)/360*scale)+2)
             for y in range(ty(n)-1, ty(s)+2)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda t: _ensure_terrarium_tile(*t), tiles))
    dem = sample_terrarium_grid(bounds, width, height)
    import prepare_hangzhou_4districts as legacy
    legacy.HZ_DETAIL_DIR = source/'detail'
    lc = build_wide_landcover(bounds, width, height, dem)
    raster = out/'raster'
    raster.mkdir(parents=True, exist_ok=True)
    save_raster_json(raster/'dem.json', 'hangzhou-metro-dem', bounds, dem, True)
    save_raster_json(raster/'landcover.json', 'hangzhou-metro-landcover', bounds, lc, False)
    grids = [RasterGrid(json.loads((raster/f'{name}.json').read_text())) for name in ('dem', 'landcover')]
    water = compute_water_elevation_field(*grids)
    ground = compute_bare_ground(*grids, water)
    save_raster_json(raster/'ground.json', 'hangzhou-metro-ground', bounds, ground, True)
    provenance = {'bounds': bounds, 'terrain': terrarium_entry('hangzhou', bounds, width, height),
                  'landcoverDerivation': {'generator': 'pipeline/prepare_hangzhou_4districts.py:build_wide_landcover',
                                         'generatorSha256': sha(Path('pipeline/prepare_hangzhou_4districts.py')),
                                         'sourceDistrictSha256': {code: sha(source/f'detail/{code}.ndjson.gz') for code in DISTRICTS},
                                         'notes': 'Terrain/elevation and all ten supplied district OSM layers; optional ESA WorldCover overlay in the documented Xiaoshan core patch.'},
                  'method': 'One shared pixel-centre grid; deterministic district bare-ground estimator, mapped OSM water and land-use mask. No surveyed terrain, roof heights or hydraulic stages asserted.',
                  'inputTiles': {f'{z}-{x}-{y}.png': sha(Path('raw-sources/terrarium-z13')/f'{z}-{x}-{y}.png') for z,x,y in tiles},
                  'rasterSha256': {name: sha(raster/f'{name}.json') for name in ('dem', 'ground', 'landcover')}}
    save(raster/'provenance.json', provenance)
    print(f'Shared raster: {width} × {height}; measured source relief {dem.min():.2f}–{dem.max():.2f} m', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-dir', type=Path, default=SOURCE)
    p.add_argument('--out-dir', type=Path, default=OUT)
    p.add_argument('--bounds', nargs=4, type=float, default=BOUNDS)
    p.add_argument('--width', type=int, default=1280)
    p.add_argument('--height', type=int, default=960)
    p.add_argument('--osm-only', action='store_true')
    p.add_argument('--raster-only', action='store_true')
    a = p.parse_args()
    if not a.raster_only:
        prepare_osm(a.source_dir, a.out_dir, a.bounds)
    if not a.osm_only:
        prepare_raster(a.source_dir, a.out_dir, a.bounds, a.width, a.height)


if __name__ == '__main__':
    main()
