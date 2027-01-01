#!/usr/bin/env python3
"""Extend the continuous Shanghai metropolitan build to Hongqiao Airport.

Re-use the audited source archive and ground-grid tools, explicitly assign the
21 functional-airport footprint keys, and integrate the airport's independently
compiled transport surface as the only owner of its detailed road centre-lines.
"""
import argparse
import json
import math
import os
import shutil
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from heapq import heappop, heappush, heapify
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import LocalENU, RasterGrid, _parse_height, build_buildings_lods, ROAD_STYLES, _ground_at_lonlat, _bridge_way
from build_shanghai_metro_context import (
    CITY, DISTRICTS, MeshENU, assign_districts, build_tile, digest, footprint,
    midpoint, partition, read, save, verify,
)
from build_overseas_metro import exclusion, excluded_record
from export_shanghai_metro import export_metro

RAW = Path('raw-sources/shanghai/metro-hongqiao')
OLD = Path('raw-sources/shanghai/metro')
AIRPORT = Path('raw-sources/shanghai/hongqiao-airport')
AIRPORT_SLUG = 'hongqiao-airport'
MIN_AREA = 18.0
GRID = {'cols': 6, 'rows': 3, 'matchLodEdges': True}


def layer(archive, name):
    path = next(n for n in archive.namelist() if n.endswith(f'/{name}.geojson'))
    return json.loads(archive.read(path))


def read_osm(path):
    with zipfile.ZipFile(path) as archive:
        return {name: layer(archive, name) for name in ('building', 'road', 'water')}


def read_buildings(data):
    result = {footprint(f): f for f in data['features']}
    if len(result) != len(data['features']):
        raise ValueError('Duplicate footprint identity in OSM archive')
    return result


def source_id(feature):
    p = feature['properties']
    oid = p.get('osm_id') or p.get('osmId') or p.get('wayId') or p.get('id') or feature.get('id')
    if oid is None:
        raise ValueError(f'Road ownership segment missing source ID: {p}')
    return str(oid).split('/')[-1]


def lines(geometry):
    return [g for g in sh.get_parts(geometry) if g.geom_type == 'LineString' and g.length > 1e-12]


def height_candidates(buildings, old_keys):
    result = []
    for key, feature in buildings.items():
        if key in old_keys:
            continue
        p = feature['properties']
        h = _parse_height(p)
        if h is None or h < 100:
            continue
        row = {'osm': f'{key[0]}/{key[1]}', 'centroid': list(key[2:]), 'name': p.get('name'),
               'reportedHeight': p.get('height'), 'reportedLevels': p.get('building:levels'),
               'compilerHeightM': h, 'status': 'source-levels-estimate-unverified'}
        if p.get('height'):
            row['status'] = 'source-height-unverified'
        if str(key[1]) == '1156899170':
            row.update({'identifiedSite': '宝石园20号楼（宝石大楼），田林路487号，古美路1595号',
                        'status': 'source-height-pending-independent-confirmation',
                        'review': 'The OSM way gives 120m and 28 storeys. A municipal high-tech enterprise list independently identifies the address as Baoshi Garden Building 20. Commercial listings give 25 or 27 storeys; no independently documented architectural height was found. The reported 120m remains a source-tag candidate requiring verification and individual refinement.',
                        'referenceUrls': ['https://www.openstreetmap.org/way/1156899170',
                                          'https://stcsm.sh.gov.cn/cmsres/1b/1bfa5c059a95468d88f64e6b47e1d790/36664caaf6d3584ef48caced4e279920.pdf#page=384',
                                          'https://www.lezubangong.com/news/503.html',
                                          'https://www.taolouwang.cn/rent/2853/']})
        result.append(row)
    return sorted(result, key=lambda row: row['osm'])


def inventory(raw, airport):
    source = read_osm(raw / 'osm.zip')
    buildings = read_buildings(source['building'])
    old = read_buildings(read_osm(OLD / 'osm.zip')['building'])
    if old.keys() - buildings.keys():
        raise ValueError('Extended source drops archived Shanghai footprints')
    airport_archive = airport / 'osm/hongqiao-airport.zip'
    airport_keys = read_buildings(read_osm(airport_archive)['building'])
    if airport_keys.keys() - buildings.keys():
        raise ValueError('Airport functional-area footprint missing from the full-city extract')
    declared_keys = read(airport / 'functional-building-keys.json')['keys']
    if set(declared_keys) != {f'{key[0]}/{key[1]}' for key in airport_keys}:
        raise ValueError('Airport source archive differs from its reviewed functional-area inventory')
    return source, buildings, old, airport_keys


def osm_node_topology(ids, pbf):
    """Identify shared nodes from the original PBF, not road intersections in XY."""
    import osmium
    result = {}

    class Handler(osmium.SimpleHandler):
        def way(self, way):
            if str(way.id) not in ids:
                return
            result[str(way.id)] = {(round(node.location.lon, 7), round(node.location.lat, 7)): str(node.ref)
                                   for node in way.nodes if node.location.valid()}
    Handler().apply_file(str(pbf), locations=True)
    return result


def grade_envelope(adjacency, seeds, grade=.07):
    """Maximum permissible lower envelope along actual graph distances."""
    values = {key: -math.inf for key in adjacency}
    values.update(seeds)
    heap = [(-y, key) for key, y in seeds.items()]
    heapify(heap)
    while heap:
        negative, key = heappop(heap)
        height = -negative
        if height < values[key] - 1e-8:
            continue
        for other, distance in adjacency[key].items():
            candidate = height - grade * distance
            if candidate > values[other] + 1e-8:
                values[other] = candidate
                heappush(heap, (-candidate, other))
    return values


def plan_airport_ownership(road_features, ownership_file, grids, grade, pbf):
    """Subtract actual visible segments. Smooth grade on genuine OSM nodes near the boundary."""
    overlay = read(ownership_file)['features']
    grouped = defaultdict(list)
    endpoints = defaultdict(list)
    origin = (grade['origin']['lon'], grade['origin']['lat'])
    enu = LocalENU(*origin)
    offset = np.array(origin)
    scale = np.array([enu.m_per_lon, -enu.m_per_lat])

    def project(xy):
        return (xy - offset) * scale

    def unproject(xy):
        return np.asarray(xy) / scale + offset

    def feature_from_line(feature, geom, props=None):
        return {**feature, 'properties': props or feature['properties'],
                'geometry': mapping(sh.transform(geom, unproject))}

    for f in overlay:
        props = f['properties']
        if not props.get('surfaceVisible', True) or props.get('railway') or props.get('aeroway'):
            continue
        oid = source_id(f)
        coordinates = np.asarray(f['geometry']['coordinates'], dtype=float)[:, :2]
        heights = props['altitudesM']
        if len(heights) != len(coordinates) or not np.isfinite(heights).all():
            raise ValueError(f'Invalid airport road profile {oid}')
        local = project(coordinates)
        grouped[oid].append(sh.LineString(local))
        endpoints[oid].extend([(local[0], float(heights[0])), (local[-1], float(heights[-1]))])
    mapped = {oid: sh.union_all(parts) for oid, parts in grouped.items() if parts}
    removal = Counter()
    unaffected, near_parts = [], []
    w, s, e, n = grade['bounds']
    limits = project(np.array([[w, n], [e, s]]))
    margin = 600.
    near_box = sh.box(*(limits[0] - margin), *(limits[1] + margin))
    dem, ground, _ = grids

    def match_endpoint(point, oid):
        candidates = endpoints[oid]
        if not candidates:
            return None
        nearest = min(candidates, key=lambda value: np.linalg.norm(value[0] - point))
        return nearest if np.linalg.norm(nearest[0] - point) <= .04 else None

    for f in road_features:
        oid = source_id(f)
        original = sh.transform(sh.force_2d(shape(f['geometry'])), project)
        if not near_box.intersects(original):
            unaffected.append(f)
            continue
        cover = mapped.get(oid)
        # Densified source coordinates are rounded to eight decimal degrees.
        # A 2cm metric tolerance absorbs that numerical difference only.
        cut = original.difference(cover.buffer(.02)) if cover is not None else original
        if cover is not None:
            removed_length = original.length - cut.length
            if removed_length > .001:
                removal[oid] += removed_length
        for line in lines(cut):
            if line.length < .04:
                continue
            for outer in lines(line.difference(near_box)):
                unaffected.append(feature_from_line(f, outer))
            for part in lines(line.intersection(near_box)):
                coords = np.asarray(part.coords)
                a = match_endpoint(coords[0], oid)
                b = match_endpoint(coords[-1], oid)
                if a is not None:
                    coords[0] = a[0]
                if b is not None:
                    coords[-1] = b[0]
                near_parts.append({'feature': f, 'coords': coords, 'airportEndpoints': (a, b)})

    topology = osm_node_topology({source_id(p['feature']) for p in near_parts}, pbf)
    points, baseline, graph = {}, {}, defaultdict(dict)
    fixed_airport, outer_candidates, anchor_records = {}, {}, defaultdict(list)

    def ordinary_height(point, props):
        lon, lat = unproject(point)
        y = _ground_at_lonlat(dem, ground.arr, float(lon), float(lat)) + ROAD_STYLES[props['highway']][1]
        return max(6.0, y + 4.2) if _bridge_way(props, True) else y

    for part in near_parts:
        feature = part['feature']
        oid = source_id(feature)
        coords = part['coords']
        sampled = [coords[0]]
        for a, b in zip(coords[:-1], coords[1:]):
            intervals = max(1, math.ceil(np.linalg.norm(b - a) / 12.))
            sampled.extend(a + (b - a) * (i / intervals) for i in range(1, intervals + 1))
        keys = []
        for point in sampled:
            lon, lat = unproject(point)
            entry = topology.get(oid, {}).get((round(float(lon), 7), round(float(lat), 7)))
            key = f'osm/{entry}' if entry is not None else f'way/{oid}/{point[0]:.3f}/{point[1]:.3f}'
            if keys and keys[-1] == key:
                continue
            if key in points and np.linalg.norm(points[key] - point) > .02:
                raise ValueError(f'Inconsistent OSM graph node {key}')
            points[key] = point
            target = ordinary_height(point, feature['properties'])
            baseline[key] = max(target, baseline.get(key, target))
            graph[key]
            keys.append(key)
        if len(keys) < 2:
            continue
        part['keys'] = keys
        for a, b in zip(keys[:-1], keys[1:]):
            distance = float(np.linalg.norm(points[a] - points[b]))
            if distance > .001:
                graph[a][b] = distance
                graph[b][a] = distance
        for key, match in zip((keys[0], keys[-1]), part['airportEndpoints']):
            if match is not None:
                value = match[1]
                if key in fixed_airport and abs(value - fixed_airport[key]) > .002:
                    raise ValueError(f'Inconsistent airport source endpoint grade at {key}')
                fixed_airport[key] = value
                anchor_records[key].append({'osmWayId': oid, 'lonLat': unproject(match[0]).tolist(), 'oldAltM': value})
            elif near_box.boundary.distance(sh.Point(points[key])) < .04:
                outer_candidates[key] = baseline[key]
    if not fixed_airport:
        raise ValueError('The airport road source had no shared boundary endpoints')
    lower = grade_envelope(graph, fixed_airport)
    upper_negative = grade_envelope(graph, {k: -y for k, y in fixed_airport.items()})
    conflict = max((lower[k] + upper_negative[k] for k in graph if math.isfinite(lower[k])), default=0.)
    if conflict > .005:
        corrections = [{**entry, 'nodeKey': key, 'minimumAltM': round(lower[key] + .001, 3)}
                       for key, entries in anchor_records.items() for entry in entries if lower[key] - fixed_airport[key] > .005]
        save(RAW / 'airport-boundary-minimums.json', {'source': 'Actual shared OSM PBF road topology outside Hongqiao; grade lower envelope propagated from existing airport boundary endpoint heights at 7%.', 'corrections': corrections})
        raise ValueError(f'Airport anchor graph is incompatible with its 7% grade assumption: {conflict:.3f}m, {len(corrections)} endpoint corrections in airport-boundary-minimums.json')
    active = {k for k in graph if math.isfinite(lower[k])}
    # Retain the original context height at the outer apron where possible.
    # The airport graph anchors are authoritative. Inconsistent outer generic
    # heights are resolved against the same slope-limited estimate instead.
    smoothed = grade_envelope(graph, baseline)
    values = {k: max(lower[k], min(-upper_negative[k], smoothed[k])) for k in active}
    proposed = {**fixed_airport, **{k: baseline[k] for k in outer_candidates if k in active and
                                  lower[k] - .001 <= baseline[k] <= -upper_negative[k] + .001}}
    trial_lower = grade_envelope(graph, proposed)
    trial_upper = grade_envelope(graph, {k: -y for k, y in proposed.items()})
    if all(trial_lower[k] + trial_upper[k] <= .005 for k in active):
        values = {k: max(trial_lower[k], min(-trial_upper[k], smoothed[k])) for k in active}
    actual_grade = max(abs(values[a] - values[b]) / distance for a in active for b, distance in graph[a].items())
    max_anchor_error = max(abs(values[k] - y) for k, y in fixed_airport.items())
    if actual_grade > .0701 or max_anchor_error > .005:
        raise ValueError(f'Invalid airport road connection: slope={actual_grade}, anchor error={max_anchor_error}')

    deck_config = {}
    result = unaffected
    for part in near_parts:
        feature = part['feature']
        keys = part.get('keys')
        if not keys or keys[0] not in active:
            result.append(feature_from_line(feature, sh.LineString(part['coords'])))
            continue
        coords = np.array([points[k] for k in keys])
        ll = unproject(coords)
        heights = np.array([values[k] for k in keys])
        oid = source_id(feature)
        key = f'airport-approach-{oid}-{len(deck_config)}'
        deck_config[key] = {'polylineSamples': np.column_stack([ll, heights]).tolist(),
                            'source': 'Actual OSM way/node topology and airport owned-centrelines.geojson endpoint elevations; bounded 7% transition to estimated metropolitan road grades.'}
        result.append(feature_from_line(feature, sh.LineString(coords), {**feature['properties'], 'osm_id': key, 'sourceOsmId': oid}))
    outer_errors = [abs(values[k] - baseline[k]) for k in outer_candidates if k in active]
    return result, deck_config, {'ownedOverlayRoadIds': len(mapped), 'matchingCitySourceRoadIds': len(removal),
                    'sourceRoadIds': sorted(removal), 'sourceFeatureCountBefore': len(road_features),
                    'contextFeatureCountAfter': len(result), 'removedSourceCentrelineM': round(sum(removal.values()), 3),
                    'airportBoundaryAnchorCount': len(fixed_airport), 'connectedRoadSamples': len(active),
                    'actualOsmNodeCount': sum(k.startswith('osm/') for k in active),
                    'estimatedApproachGradeMaxPercent': round(100 * actual_grade, 5),
                    'airportBoundaryHeightMaxErrorM': round(max_anchor_error, 6),
                    'outerApronHeightMaxDifferenceM': round(max(outer_errors, default=0.), 4),
                    'outerApronHeightSampleCount': len(outer_errors), 'apronWidthM': margin,
                    'gradedSourceSegments': len(deck_config),
                    'method': 'Difference of actual visible airport road centre-line geometry against matching OSM city ways. Use original PBF node IDs for junction topology. Preserve the airport source endpoint height exactly, solve estimated road grades with a 7% network constraint through a 600m apron, and retain ordinary context heights at the outer boundary whenever consistent.'}


@dataclass(frozen=True)
class GradePlane:
    airport_origin: tuple
    tile_origin: tuple
    parameters: tuple

    def __call__(self, xz):
        source = LocalENU(*self.airport_origin)
        tile = LocalENU(*self.tile_origin)
        points = np.asarray(xz, dtype=float)
        lon = tile.lon0 + points[:, 0] / tile.m_per_lon
        lat = tile.lat0 - points[:, 1] / tile.m_per_lat
        base, east, south = self.parameters
        return base + east * (lon - source.lon0) * source.m_per_lon - south * (lat - source.lat0) * source.m_per_lat


def grade_polygon(grade):
    origin = (grade['origin']['lon'], grade['origin']['lat'])
    enu = LocalENU(*origin)
    offset = np.array(origin)
    scales = np.array([enu.m_per_lon, -enu.m_per_lat])
    mask = sh.transform(shape(grade['pavementMask']), lambda xy: (xy - offset) * scales)
    core = mask.buffer(float(grade['coreBufferM']))
    return sh.transform(core, lambda xy: xy / scales + offset)


def tile_grade(tile, grade, core):
    area = sh.intersection(core, sh.box(*tile['bounds']))
    if area.is_empty or area.area == 0:
        return ()
    origin = midpoint(tile['bounds'])
    tile_origin = (origin['lon'], origin['lat'])
    airport_origin = (grade['origin']['lon'], grade['origin']['lat'])
    local = LocalENU(*tile_origin)
    projected = sh.transform(area, lambda xy: (xy - np.array(tile_origin)) * [local.m_per_lon, -local.m_per_lat])
    plane = grade['plane']
    fn = GradePlane(airport_origin, tile_origin, (plane['yAtOriginM'], plane['slopeEast'], plane['slopeSouth']))
    return ((projected, fn),)


def audit_runway_ground(city, tiles, grade):
    """Sample the actual terrain facets along both paved runway axes and edges."""
    from validate_district_water import mesh
    source = LocalENU(grade['origin']['lon'], grade['origin']['lat'])
    plane = grade['plane']
    checks = []
    for runway in grade['runways']:
        first, last = [np.asarray(source.to_xz(*p)) for p in runway['endpoints']]
        direction = (last - first) / np.linalg.norm(last - first)
        normal = np.array([-direction[1], direction[0]])
        # Keep the stations just inside both mapped ends and paved side edges.
        for t in np.linspace(.005, .995, 100):
            for lateral in (-.4 * runway['widthM'], 0., .4 * runway['widthM']):
                x, z = first + t * (last - first) + normal * lateral
                ll = (source.lon0 + x / source.m_per_lon, source.lat0 - z / source.m_per_lat)
                expected = plane['yAtOriginM'] + x * plane['slopeEast'] + z * plane['slopeSouth']
                checks.append((ll, expected))
    summary = {}
    for lod in ('low', 'mid'):
        errors = []
        for tile in tiles:
            w, s, e, n = tile['bounds']
            selected = [(ll, expected) for ll, expected in checks if w <= ll[0] <= e and s <= ll[1] <= n]
            if not selected:
                continue
            frame = LocalENU(tile['origin']['lon'], tile['origin']['lat'])
            xz = np.asarray([frame.to_xz(*ll) for ll, _ in selected])
            expected = np.asarray([h for _, h in selected])
            p, idx = mesh(city / tile['layers']['terrain'][lod])
            triangles = p[idx].astype(float)
            uv = triangles[:, :, [0, 2]]
            cross = (uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 1, 1] - uv[:, 0, 1]) * (uv[:, 2, 0] - uv[:, 0, 0])
            upward = cross < -1e-7
            uv, triangles = uv[upward], triangles[upward]
            from district_hydrology import _bary
            k, j = sh.STRtree(sh.polygons(uv)).query(sh.points(xz), predicate='intersects')
            if len(np.unique(k)) != len(xz):
                raise ValueError(f'{tile["id"]} {lod}: missing terrain under a runway observation')
            actual = np.sum(_bary(xz[k], uv[j]) * triangles[j, :, 1], axis=1)
            errors.extend((actual - expected[k]).tolist())
        if len(errors) < len(checks) or max(abs(e) for e in errors) > .005:
            raise ValueError(f'City {lod} terrain deviates from the shared pavement grade: {max(abs(e) for e in errors)}m')
        summary[lod] = {'sampleCount': len(checks), 'facetHits': len(errors), 'maxAbsoluteGradeErrorM': round(max(abs(e) for e in errors), 7),
                        'minimumClearanceToRunwayPavementM': round(.10 - max(errors), 7)}
    return summary


def filter_context(parts, owners, styles, old_keys):
    excluded = []
    retained_legacy_tags = []
    for tile in parts:
        origin = midpoint(tile['bounds'])
        enu = MeshENU(origin['lon'], origin['lat'])
        remaining = []
        raw_count = len(tile['buildings'])
        for feature in tile['buildings']:
            key = footprint(feature)
            reason, area = exclusion(feature, enu, tile['bounds'], MIN_AREA, styles)
            # Existing city districts were already filtered/compiled using
            # the historical source convention. Preserve those footprints.
            # The compiler's preserveSourceInventory remains restricted to
            # this prefiltered archive and functional-airport keys.
            if reason in ('underground-or-tunnel', 'compiler-unmeasured-rail-station', 'compiler-unmeasured-transport-exit') and (key in old_keys or key in owners):
                retained_legacy_tags.append(excluded_record(feature, reason))
                reason = None
            if reason:
                if key in owners:
                    raise ValueError(f'Metro geometry would omit a district-owned footprint: {key}, {reason}')
                excluded.append({'tileId': tile['id'], **excluded_record(feature, reason, area)})
                continue
            remaining.append(feature)
        tile['rawInputCount'] = raw_count
        tile['buildings'] = remaining
        tile['outside'] = [f for f in remaining if footprint(f) not in owners]
        if not remaining or not tile['outside'] or not tile['roads']:
            raise ValueError(f"Empty required context mesh in tile {tile['id']}")
    return excluded, retained_legacy_tags


def compile_variants(stage, raw, kept, districts, removed, grids):
    """Recompile the historic Bund ownership variants, leaving all district files intact."""
    dem, ground, cover = grids
    variants = {}
    out = stage / 'metro/districts'
    out.mkdir(parents=True, exist_ok=True)
    cfg = {'minimumBuildingAreaM2': MIN_AREA, 'preserveSourceInventory': True}
    for slug, count in removed.items():
        folder = CITY / slug
        manifest = districts[slug]
        origin = manifest['origin']
        existing = folder / 'region-config.json'
        region_config = {**(read(existing) if existing.is_file() else {}), **cfg}
        _, _, stats = build_buildings_lods(raw / f'{slug}-low.glb', out / f'{slug}-mid.glb', kept[slug], dem,
                                             ground.arr, cover, LocalENU(origin['lon'], origin['lat']), manifest['bounds'],
                                             folder / 'landmarks/registry.json', folder / 'building/references/style-overrides.json', region_config)
        old = manifest['stats']
        skipped = old['landmarkCutouts'] - stats['landmarkCutouts']
        if not (0 <= skipped <= count and stats['buildingsLow'] + count == old['buildingsCount'] and
                stats['buildingsMid'] + count - skipped == old['buildingsMidCount']):
            raise ValueError(f'{slug}: overlap variant no longer matches the historical source inventory {stats}')
        variants[slug] = {'buildings': {'mid': f'../metro/districts/{slug}-mid.glb'}}
    return variants


def artifact_paths(tiles, variants):
    result = set()
    for tile in tiles:
        for entry in tile['layers'].values():
            result.update(entry.values() if isinstance(entry, dict) else [entry])
    for slug in variants:
        if 'buildings' in variants[slug]:
            result.add(f'metro/districts/{slug}-mid.glb')
    return result


def build(raw, airport, stage, jobs):
    source, buildings, old, airport_keys = inventory(raw, airport)
    grade_path = airport / 'raster/airfield-grade.json'
    grade = read(grade_path)
    ground_data = read(raw / 'raster/ground-airfield.json')
    if ground_data['airfieldGrade']['sourceSHA256'] != digest(grade_path):
        raise ValueError('Airport and metropolitan terrain grade source hashes differ')
    grids = tuple(RasterGrid(read(raw / 'raster' / name)) for name in ('dem.json', 'ground-airfield.json', 'landcover.json'))
    bounds = grids[0].bounds
    if any(g.bounds != bounds or g.arr.shape != grids[0].arr.shape for g in grids):
        raise ValueError('Unaligned expanded city raster')
    districts = {slug: read(CITY / slug / 'manifest.json') for slug in (*DISTRICTS, AIRPORT_SLUG)}
    district_keys = {}
    for slug, d in districts.items():
        if slug == AIRPORT_SLUG:
            district_keys[slug] = list(airport_keys)
        else:
            w, s, e, n = d['bounds']
            district_keys[slug] = [key for key in old if w <= key[2] <= e and s <= key[3] <= n]
    owners, kept, removed, overlaps, styles = assign_districts(buildings, districts, district_keys=district_keys)
    if len(kept[AIRPORT_SLUG]) != len(airport_keys):
        raise ValueError('Airport source ownership is incomplete')
    style_path = raw / 'district-styles.json'
    save(style_path, {'overrides': styles})
    ownership_file = airport / 'transport-output/roads/owned-centrelines.geojson'
    roads, airport_decks, roads_audit = plan_airport_ownership(source['road']['features'], ownership_file, grids, grade, Path('raw-sources/pudong/osm/shanghai.osm.pbf'))
    water = source['water']['features']
    parts = partition(bounds, buildings, owners, roads, water, cols=GRID['cols'], rows=GRID['rows'])
    excluded, retained_tags = filter_context(parts, owners, styles, old)
    variants = compile_variants(stage, raw, kept, districts, removed, grids)
    airport_layers = districts[AIRPORT_SLUG]['layers']
    variants[AIRPORT_SLUG] = {k: airport_layers[k] for k in ('airfield', 'airfieldNetwork', 'roads', 'ambientPaths')}
    grade_core = grade_polygon(grade)
    cfg = {'minimumBuildingAreaM2': MIN_AREA, 'preserveSourceInventory': True}
    road_decks = {str(key): deck for d in districts.values() for key, deck in d.get('roadDecks', {}).items()}
    road_decks.update(airport_decks)
    road_cfg = {'waterLevelM': 0.0, 'roadDecks': road_decks}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks = [pool.submit(build_tile, t, grids, style_path, city=stage, level=0.0,
                             road_config=road_cfg, match_lod_edges=True, site_grades=tile_grade(t, grade, grade_core),
                             building_config=cfg, preserve_ground_banks=True) for t in parts]
        tiles = [task.result() for task in tasks]
    totals = Counter()
    heights = Counter()
    for t, part in zip(tiles, parts):
        stats = t['stats']
        stats['inputFootprints'] = part['rawInputCount']
        totals.update({k: stats[k] for k in ('buildingsCount', 'contextBuildingsCount', 'inputFootprints')})
        heights.update(stats['heightSources'])
    if totals['inputFootprints'] != len(buildings) or totals['buildingsCount'] != totals['contextBuildingsCount'] + len(owners):
        raise ValueError('Metropolitan footprint ownership does not reconcile')
    compiler_area_exclusions = [f for t in tiles for f in t.pop('belowMinimumArea')]
    if totals['buildingsCount'] + len(excluded) + len(compiler_area_exclusions) != len(buildings):
        raise ValueError('Unexpected omission from extended OSM inventory')
    counts = [m['stats'] for m in districts.values()]
    totals.update({'districtFootprints': len(owners), 'districtDuplicatesRemoved': len(overlaps),
                   'districtBuildingsMidCount': sum(c['buildingsMidCount'] for c in counts) - len(overlaps),
                   'landmarksCount': sum(c['landmarksCount'] for c in counts),
                   'landmarkBuildingsCount': sum(c.get('landmarkBuildingsCount', c['landmarksCount']) for c in counts),
                   'landmarkCutouts': sum(c['landmarkCutouts'] for c in counts), 'roadWaysClipped': len(roads),
                   'waterPolygons': len(water), 'airportFunctionalFootprints': len(airport_keys),
                   'archivedSourceFootprints': len(old), 'newWestSourceFootprints': len(buildings)-len(old)})
    paths = artifact_paths(tiles, variants)
    for field in ('airfield', 'roads'):
        uri = f'{AIRPORT_SLUG}/{airport_layers[field]}'
        destination = stage / uri
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CITY / uri, destination)
        paths.add(uri)
    runway_ground_audit = audit_runway_ground(stage, tiles, grade)
    artifacts = {uri: {'bytes': (stage / uri).stat().st_size, 'sha256': digest(stage / uri)} for uri in sorted(paths)}
    refs = [dict(ref) for ref in districts['pudong']['attribution']]
    refs[0]['notes'] = 'Geofabrik Shanghai snapshot ' + source['building']['timestamp'] + '. Expanded central Shanghai and Hongqiao transport precinct. OpenStreetMap derived geometry under ODbL 1.0.'
    refs[-1]['notes'] = 'Original parametric geometry. See district building ledgers, airport transport dossier and this metropolitan provenance.'
    candidates = height_candidates(buildings, old)
    candidate_path = stage / 'metro/context-height-candidates.json'
    save(candidate_path, {'schemaVersion': 'theworld.context-height-candidates/v1', 'thresholdM': 100,
                          'extent': 'new western connection strip outside archived central Shanghai',
                          'unverifiedSourceHeightCount': sum(row['reportedHeight'] is not None for row in candidates),
                          'unverifiedSourceLevelCount': sum(row['reportedHeight'] is None for row in candidates),
                          'candidates': candidates})
    ledger = {'schemaVersion': 'theworld.metro-provenance/v1', 'bounds': bounds, 'tileGrid': GRID,
              'compiler': 'pipeline/build_shanghai_metro_airport_context.py', 'osmTimestamp': source['building']['timestamp'],
              'sources': refs, 'groundProcessing': ground_data['processing'],
              'airfieldGrade': {'sha256': digest(grade_path), 'plane': grade['plane'], 'coreBufferM': grade['coreBufferM'],
                                'blendWidthM': grade['blendWidthM'], 'source': grade['groundSource'],
                                'observationStats': grade['observationStats'], 'limitations': grade['limitations'],
                                'affectedPixels': ground_data['airfieldGrade']['affectedPixels'],
                                'runwayMeshAudit': runway_ground_audit,
                                'method': 'Use the same DEM-fit pavement plane as airport visuals. Constrain the exact 75m pavement core polygon in both metropolitan terrain meshes; feather the neighbouring raster over 85m.'},
              'inputSha256': {p: digest(raw / p) for p in ('osm.zip', 'raster/dem.json', 'raster/ground.json', 'raster/ground-airfield.json', 'raster/landcover.json', 'district-styles.json')},
              'airportSourceSHA256': {str(p.relative_to(airport)): digest(p) for p in (grade_path, airport / 'aoi.geojson', airport / 'functional-building-keys.json', airport / 'osm/hongqiao-airport.zip', ownership_file, airport / 'raster/ground.json', airport / 'raster/ground-airfield.json')},
              'districtBuildingLedgers': [f'{slug}/building/index.json' for slug in districts],
              'districtPriority': list(districts), 'districtVariants': variants, 'excludedCopies': dict(removed),
              'excludedFootprints': overlaps, 'compilerExclusions': excluded, 'below18SquareMetres': compiler_area_exclusions,
              'retainedPrecompiledInventoryTags': retained_tags,
              'airportOwnership': {'footprintKeys': [list(k) for k in airport_keys], 'otherBoundingRectangleFootprintsRemainContext': True,
                                   'method': 'Actual aerodrome and railway/traffic precinct functional mask from the source archive. Keep complete selected building polygons; do not assign all buildings within the rectangular airport view.'},
              'airportRoadOwnership': roads_audit, 'roadDecks': road_decks, 'contextHeightCandidates': {'uri': 'metro/context-height-candidates.json', 'sha256': digest(candidate_path), 'count': len(candidates)},
              'method': 'Compile full original OSM geometry at exactly one tile by source identity and centroid. Preserve the previous eight detailed districts and assign only the independently reviewed functional airport footprint set. Use one extended cell-centred ground raster and matching low/mid shoreline triangulation at every shared tile boundary. Airport road and airfield assets own their actual source segments and are loaded as overlays. Preserve the prior 0m reference water stage as a schematic datum; no live tide or surveyed inland stage is asserted.',
              'stats': dict(totals), 'artifacts': artifacts}
    save(stage / 'metro/provenance.json', ledger)
    previous = read(CITY / 'metro.json')
    spawns = dict(previous['spawnPoints'])
    if 'drone' in districts[AIRPORT_SLUG]['spawnPoints']:
        spawns['airportDrone'] = districts[AIRPORT_SLUG]['spawnPoints']['drone']
    manifest = {'schemaVersion': previous['schemaVersion'], 'buildId': 'metro-' + digest(stage / 'metro/provenance.json')[:12],
                'id': CITY.as_posix(), 'name': '上海市中心城区与虹桥国际机场', 'nameEn': 'Central Shanghai and Hongqiao International Airport',
                'description': '从虹桥国际机场与高铁综合枢纽，穿过上海西部城区，沿苏州河抵达外滩、陆家嘴和杨浦滨江的连续地表。',
                'adcode': '310000', 'origin': midpoint(bounds), 'bounds': bounds, 'coordinateSystem': previous['coordinateSystem'],
                'waterLevelM': 0.0, 'lighting': previous['lighting'], 'spawnPoints': spawns,
                'districts': [m['id'] for m in districts.values()], 'districtLayers': variants, 'contextTiles': tiles,
                'provenance': 'metro/provenance.json', 'tileGrid': GRID,
                'stats': {**totals, 'heightSources': dict(heights), 'maxBuildingHeightM': max(c['maxBuildingHeightM'] for c in counts),
                          'elevationRangeM': [round(float(fn(grids[1].arr)), 3) for fn in (np.min, np.max)],
                          'contextBytes': sum(v['bytes'] for v in artifacts.values())},
                'license': previous['license'], 'attribution': refs}
    save(stage / 'metro.json', manifest)
    verify(stage, cols=GRID['cols'], rows=GRID['rows'], match_lod_edges=True, context_only=True)
    print('Staged extended city:', manifest['stats'], flush=True)
    return manifest, ledger


def refresh_staged_metadata(raw, airport, stage):
    """Refresh only independently frozen region overlays and registry metadata."""
    manifest = read(stage / 'metro.json')
    ledger = read(stage / 'metro/provenance.json')
    for name, expected in ledger['inputSha256'].items():
        if digest(raw / name) != expected:
            raise ValueError(f'Staged metropolitan geometry source changed: {name}')
    for name, expected in ledger['airportSourceSHA256'].items():
        if digest(airport / name) != expected:
            raise ValueError(f'Staged airport geometry source changed: {name}')
    districts = {slug: read(CITY / slug / 'manifest.json') for slug in (*DISTRICTS, AIRPORT_SLUG)}
    styles = {}
    for slug in districts:
        for oid, value in read(CITY / slug / 'building/references/style-overrides.json')['overrides'].items():
            styles.setdefault(oid, value)
    if styles != read(raw / 'district-styles.json')['overrides']:
        raise ValueError('District building styles changed after staged compilation')
    counts = [m['stats'] for m in districts.values()]
    if (sum(c['buildingsCount'] for c in counts) - manifest['stats']['districtDuplicatesRemoved'] != manifest['stats']['districtFootprints'] or
        sum(c['buildingsMidCount'] for c in counts) - manifest['stats']['districtDuplicatesRemoved'] != manifest['stats']['districtBuildingsMidCount'] or
        sum(c['landmarkCutouts'] for c in counts) != manifest['stats']['landmarkCutouts']):
        raise ValueError('District building ownership or cutouts changed after staged compilation')
    stats = {
        'landmarksCount': sum(c['landmarksCount'] for c in counts),
        'landmarkBuildingsCount': sum(c.get('landmarkBuildingsCount', c['landmarksCount']) for c in counts),
    }
    manifest['stats'].update(stats)
    ledger['stats'].update(stats)
    airport_layers = districts[AIRPORT_SLUG]['layers']
    override = {k: airport_layers[k] for k in ('airfield', 'airfieldNetwork', 'roads', 'ambientPaths', 'roadNetwork') if k in airport_layers}
    manifest['districtLayers'][AIRPORT_SLUG] = override
    ledger['districtVariants'][AIRPORT_SLUG] = override
    for field in ('airfield', 'roads'):
        uri = f'{AIRPORT_SLUG}/{airport_layers[field]}'
        shutil.copy2(CITY / uri, stage / uri)
        ledger['artifacts'][uri] = {'bytes': (stage / uri).stat().st_size, 'sha256': digest(stage / uri)}
    for key in ('overview', 'drone'):
        if key in districts[AIRPORT_SLUG]['spawnPoints']:
            manifest['spawnPoints'][f'airport{key.capitalize()}'] = districts[AIRPORT_SLUG]['spawnPoints'][key]
    ledger['sourcePbfSha256'] = digest(Path('raw-sources/pudong/osm/shanghai.osm.pbf'))
    published_grade = CITY / AIRPORT_SLUG / 'airfield/grade.json'
    if digest(published_grade) != ledger['airfieldGrade']['sha256']:
        raise ValueError('Published airport grade differs from the context grade')
    ledger['airfieldGrade']['uri'] = published_grade.relative_to(CITY).as_posix()
    ledger['districtManifestSHA256'] = {slug: digest(CITY / slug / 'manifest.json') for slug in districts}
    ledger['districtRegistrySHA256'] = {slug: digest(CITY / slug / 'landmarks/registry.json') for slug in districts}
    boundary = CITY / AIRPORT_SLUG / 'roads/boundary-minimums.json'
    if boundary.is_file():
        ledger['airportRoadOwnership']['boundaryMinimums'] = {'uri': boundary.relative_to(CITY).as_posix(),
                                                            'sha256': digest(boundary), **read(boundary)}
    manifest['stats']['contextBytes'] = sum(v['bytes'] for v in ledger['artifacts'].values())
    save(stage / 'metro/provenance.json', ledger)
    manifest['buildId'] = 'metro-' + digest(stage / 'metro/provenance.json')[:12]
    save(stage / 'metro.json', manifest)
    verify(stage, cols=GRID['cols'], rows=GRID['rows'], match_lod_edges=True, context_only=True)
    print('Final staged city:', manifest['stats'], flush=True)
    return ledger


def publish(stage, ledger):
    """Only replace the metropolitan output after its geometry audit passed."""
    old_artifact_paths = set(read(CITY / 'metro/provenance.json')['artifacts'])
    backup = stage.parent / 'prior-metro-artifacts'
    for uri in sorted(old_artifact_paths - set(ledger['artifacts'])):
        if not uri.startswith('metro/'):
            continue
        source = CITY / uri
        if source.is_file():
            target = backup / uri
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)
    for uri in sorted(ledger['artifacts']):
        if not uri.startswith('metro/'):
            continue  # airport region is maintained and verified independently
        destination = CITY / uri
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_suffix('.incoming')
        shutil.copy2(stage / uri, temp)
        os.replace(temp, destination)
    for uri in ('metro/context-height-candidates.json', 'metro/provenance.json', 'metro.json'):
        temp = (CITY / uri).with_suffix('.incoming')
        shutil.copy2(stage / uri, temp)
        os.replace(temp, CITY / uri)
    export_metro(CITY)
    export_metro(CITY, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=RAW)
    parser.add_argument('--airport-raw', type=Path, default=AIRPORT)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--publish-staged', action='store_true', help='Reuse verified staged context geometry after independent airport metadata freezes')
    parser.add_argument('--plan-roads', action='store_true', help='Audit source road boundary continuity without compiling GLBs')
    args = parser.parse_args()
    if args.verify:
        verify(CITY, cols=GRID['cols'], rows=GRID['rows'], match_lod_edges=True, context_only=True)
        m = read(CITY / 'metro.json')
        ledger = read(CITY / m['provenance'])
        grade_path = CITY / ledger['airfieldGrade']['uri']
        if digest(grade_path) != ledger['airfieldGrade']['sha256']:
            raise ValueError('Published airport grade source SHA-256 mismatch')
        print('Runway terrain:', audit_runway_ground(CITY, m['contextTiles'], read(grade_path)))
        export_metro(CITY, check=True)
        return
    if args.plan_roads:
        source, _, _, _ = inventory(args.raw, args.airport_raw)
        grids = tuple(RasterGrid(read(args.raw / 'raster' / name)) for name in ('dem.json', 'ground-airfield.json', 'landcover.json'))
        grade = read(args.airport_raw / 'raster/airfield-grade.json')
        _, _, audit = plan_airport_ownership(source['road']['features'], args.airport_raw / 'transport-output/roads/owned-centrelines.geojson', grids, grade, Path('raw-sources/pudong/osm/shanghai.osm.pbf'))
        print({k: v for k, v in audit.items() if k != 'sourceRoadIds'})
        return
    if args.plan:
        _, buildings, old, airport_keys = inventory(args.raw, args.airport_raw)
        print({'archiveFootprints': len(old), 'expandedFootprints': len(buildings), 'airportFunctionalFootprints': len(airport_keys),
               'westernHeightCandidates': len(height_candidates(buildings, old))})
        return
    # Same path depth as the published city, so shared relative PBR URIs
    # already resolve correctly in both the staging and final directory.
    stage = args.raw / 'staged-city'
    stage.mkdir(parents=True, exist_ok=True)
    if not args.publish_staged:
        build(args.raw, args.airport_raw, stage, args.jobs)
    ledger = refresh_staged_metadata(args.raw, args.airport_raw, stage)
    publish(stage, ledger)


if __name__ == '__main__':
    main()
