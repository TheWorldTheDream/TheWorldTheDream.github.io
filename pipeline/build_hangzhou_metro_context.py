#!/usr/bin/env python3
"""Build Hangzhou as one continuous OSM scene; administrative folders are asset storage.

Prepare sources with prepare_hangzhou_metro_sources.py first. No new detailed
region is published by this compiler. Recent-photo refinement quotas remain
explicitly pending in refinement-backlog.json. Requires NumPy and Shapely >=2.1.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import struct
from pathlib import Path
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import mapping

from build_region import (LocalENU, RasterGrid, build_buildings_lods,
                          compute_water_elevation_field, load_landmark_cutouts, build_roads_glb)
from building_footprints import BuildingIndex, polygon_key
from build_region import iter_building_footprints
from build_shanghai_metro_context import (build_tile, digest, footprint, midpoint,
                                         partition, raster_grids, read, save, verify)
from district_hydrology import _mesh, _bary, interp, osm_water_geometry, water_stages
from vector_shoreline import build_banks
from types import SimpleNamespace
from shapely.geometry import shape
from build_shanghai_metro_context import MeshENU, inspect_mesh
from export_shanghai_metro import export_metro
from sync_city_landmark_overlays import overlay_manifests, sync_city_overlays
from city_site_surfaces import compile_site_surfaces, terrain_exclusions, SiteSurfaceSampler, audit_site_surface_seams

CITY = Path('asia/china/zhejiang/hangzhou')
RAW = Path('raw-sources/hangzhou/metro')
DISTRICTS = ('xiaoshan', 'xihu', 'binjiang', 'shangcheng')
COLS, ROWS = 8, 6
BUILDING_CONFIG = {'minimumBuildingAreaM2': 18.0}


def city_grids(raw):
    dem, _, cover = raster_grids(raw)
    path = raw / 'raster/ground-controlled.json'
    ground = RasterGrid(read(path if path.exists() else raw / 'raster/ground.json'))
    return dem, ground, cover


def layer(archive, name):
    key = next(k for k in archive.namelist() if k.endswith(f'/{name}.geojson'))
    return json.loads(archive.read(key))


class HydraulicSurface:
    """One global source-derived hydraulic TIN for every tile and every LOD."""
    def __init__(self, raw):
        cache = np.load(raw / 'hydraulic-surface.npz')
        self.anchor = cache['anchor']
        self.scale = cache['scale']
        self.vertices = cache['vertices']
        self.indices = cache['indices']
        self.triangles = self.vertices[:, [0, 2]][self.indices].astype(float)
        self.tree = sh.STRtree(sh.polygons(self.triangles))
        self.stage = RasterGrid(read(raw / 'raster/water-stage.json'))

    def __call__(self, lon, lat):
        lon, lat = np.broadcast_arrays(lon, lat)
        ll = np.column_stack((lon.ravel(), lat.ravel()))
        w,s,e,n = self.stage.bounds
        ll = np.clip(ll, [w,s], [e,n])
        points = (ll - self.anchor) * self.scale
        # Bank skirts also request levels outside water. Their fallback is a
        # source-derived smooth stage estimate, never a global flood elevation.
        result = np.array([self.stage.sample(*p) for p in ll])
        i, j = self.tree.query(sh.points(points), predicate='intersects')
        rows, unique = np.unique(i, return_index=True)
        if len(rows):
            faces = j[unique]
            weights = _bary(points[rows], self.triangles[faces])
            result[rows] = (weights * self.vertices[:, 1][self.indices[faces]]).sum(axis=1)
        missing = np.setdiff1d(np.arange(len(points)), rows)
        if len(missing):
            pair, distance = self.tree.query_nearest(sh.points(points[missing]), return_distance=True, all_matches=False)
            close = distance < .02  # local float32 shoreline rounding only
            if np.any(close):
                ids, faces = missing[pair[0, close]], pair[1, close]
                weights = _bary(points[ids], self.triangles[faces])
                result[ids] = (weights * self.vertices[:, 1][self.indices[faces]]).sum(axis=1)
        return result.reshape(lon.shape)


def prepare_hydrology(raw, grids, features):
    dem, ground, cover = grids
    origin = midpoint(dem.bounds)
    enu = LocalENU(origin['lon'], origin['lat'])
    # Match the audited Qiantang identifier consumed by the shared district
    # hydraulic model; retain its original typed OSM ID in the properties.
    features = [dict(f, id='water:r8227206') if str(f.get('properties', {}).get('osm_id')) == '8227206'
                and f.get('properties', {}).get('osm_type') == 'relation' else f for f in features]
    water, mapped = osm_water_geometry(features, enu, dem.bounds, dem.bounds)
    if water.is_empty:
        raise ValueError('Hangzhou has no mapped water')
    left, top, right, bottom = water.bounds
    xs = np.arange(np.floor(left / 1200) * 1200, right + 1200, 1200)
    zs = np.arange(np.floor(top / 1200) * 1200, bottom + 1200, 1200)
    cells = sh.box(xs[:-1], zs[:-1, None], xs[1:], zs[1:, None]).ravel()
    sh.prepare(water)
    parts = sh.intersection(cells[sh.intersects(water, cells)], water)
    wet, idx = _mesh(parts[sh.area(parts) > .001])
    w, s, e, n = dem.bounds
    # Terrain grids use cell-centre posts. Hydraulic interpolation is shared
    # city-wide, so lakes and connected canals do not reset at tile boundaries.
    lons = np.linspace(w + (e-w)/(2*dem.w), e - (e-w)/(2*dem.w), dem.w)
    lats = np.linspace(n - (n-s)/(2*dem.h), s + (n-s)/(2*dem.h), dem.h)
    axis = ((lons-enu.lon0)*enu.m_per_lon, -(lats-enu.lat0)*enu.m_per_lat)
    stage = compute_water_elevation_field(dem, cover)
    levels, controls = water_stages(features, enu, wet, idx, axis, dem.arr, 'hangzhou', (*axis, stage))
    vertices = np.insert(wet, 1, levels, axis=1)
    np.savez_compressed(raw / 'hydraulic-surface.npz', vertices=vertices, indices=idx,
                        anchor=[enu.lon0, enu.lat0], scale=[enu.m_per_lon, -enu.m_per_lat])
    save(raw / 'raster/water-stage.json', {'bounds': dem.bounds, 'width': dem.w, 'height': dem.h,
         'nodata': -9999, 'values': stage.ravel().astype(float).tolist()})
    # Store one union including source-width-estimated open channels. Tile
    # clipping preserves islands and boundaries; no raster mask expands water.
    inverse = lambda xy: xy / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
    bodies = [{'type': 'Feature', 'properties': {'source': 'OSM mapped banks / open channels'},
               'geometry': mapping(sh.transform(p, inverse))} for p in sh.get_parts(water)]
    save(raw / 'hydrology.json', {'method': 'Shared hydraulic TIN over mapped banks and source-width-estimated open waterways. Lakes are level; connected rivers retain gradient-limited stages.',
         'rangeM': [float(levels.min()), float(levels.max())], 'stageReferences': controls,
         'mappedPolygonAreaM2': float(mapped.area), 'surfaceAreaM2': float(water.area),
         'triangles': len(idx), 'verticalDatum': 'Approximate terrain alignment; published lake controls and Qiantang mid-tides. No live tide, bathymetry or surveyed bare-ground claim.',
         'features': bodies})
    print('Shared hydraulic surface:', len(wet), 'vertices,', len(idx), 'triangles,', controls, flush=True)
    return bodies


def district_inventory(slug):
    """Mirror the existing compiler exactly, retaining full source outlines."""
    folder = CITY / slug
    raw = RAW.parent / slug
    with zipfile.ZipFile(raw / 'osm.zip') as archive:
        rows = layer(archive, 'building')['features']
    manifest = read(folder / 'manifest.json')
    styles = read(folder / 'building/references/style-overrides.json').get('overrides', {})
    config = read(raw / 'region-config.json')
    origin = manifest['origin']
    enu = LocalENU(origin['lon'], origin['lat'])
    registry = folder / 'landmarks/registry.json'
    index = BuildingIndex(registry, rows)
    replaced, circles = load_landmark_cutouts(registry, enu)
    accepted = list(iter_building_footprints(rows, enu, manifest['bounds'], index, styles,
                                          config, replaced, circles, low_only=True))
    by_geometry = {}
    for f in rows:
        geo = f.get('geometry') or {}
        polys = [geo['coordinates']] if geo.get('type') == 'Polygon' else geo.get('coordinates', [])
        for poly in polys:
            by_geometry[(f['properties'].get('osm_type'), str(f['properties']['osm_id']), polygon_key(poly)[0])] = (f, poly)
    features = []
    for row in accepted:
        props, raw_id, oid, _, _, _, outer, lon, lat, *_ = row
        hit = by_geometry.get((props.get('osm_type'), str(oid), polygon_key([outer])[0]))
        if hit is None:
            raise ValueError(f'{slug}: lost source outline {oid}')
        source, poly = hit
        features.append({**source, 'geometry': {'type': 'Polygon', 'coordinates': poly},
                         'properties': {**props, 'centroidLon': lon, 'centroidLat': lat}})
    if len(features) != manifest['stats']['buildingsCount']:
        raise ValueError(f'{slug}: source inventory changed: {len(features)} != {manifest["stats"]["buildingsCount"]}')
    return features


def attach_landmark_parts(buildings, districts, owners, kept):
    """Complete a registered footprint across an old district's clipping bounds.

    A landmark and its constituent parts may have centroids on opposite sides
    of the crop. Require an explicit ID, the original source district, and
    containment in an already owned outline of that very same landmark.
    """
    by_id = {}
    for key in buildings:
        kind, oid = key[:2]
        by_id.setdefault(str(oid), []).append(key)
        by_id.setdefault(f'{kind}/{oid}', []).append(key)
    for slug, manifest in districts.items():
        west, south, east, north = manifest['bounds']
        for lm in read(CITY / slug / 'landmarks/registry.json')['landmarks']:
            claims = []
            for oid in lm.get('replacesOsmIds', []):
                matches = by_id.get(str(oid), [])
                # A bare ID is insufficient if it names both a way and a relation.
                if len({key[0] for key in matches}) == 1:
                    claims.extend(matches)
            missing = [k for k in claims if k not in owners and
                       not (west <= k[2] <= east and south <= k[3] <= north) and
                       slug in buildings[k]['properties'].get('sourceDistricts', [])]
            if not missing:
                continue
            envelope = sh.union_all([sh.make_valid(shape(buildings[k]['geometry']))
                                     for k in claims if owners.get(k) == slug])
            for key in missing:
                part = sh.make_valid(shape(buildings[key]['geometry']))
                if key not in owners and part.area > 0 and envelope.covers(part):
                    owners[key] = slug
                    kept[slug].append(buildings[key])


def ownership(buildings, districts):
    owners, kept, removed, overlaps, styles = {}, {}, Counter(), [], {}
    by_outline = {}
    for key, feature in buildings.items():
        by_outline.setdefault(polygon_key(feature['geometry']['coordinates']), []).append(key)
    for slug, manifest in districts.items():
        kept[slug] = []
        registry = read(CITY / slug / 'landmarks/registry.json')['landmarks']
        protected = {str(i).split('/')[-1] for lm in registry for i in lm.get('replacesOsmIds', [])}
        styles.update(read(CITY / slug / 'building/references/style-overrides.json').get('overrides', {}))
        for f in district_inventory(slug):
            key = footprint(f)
            if key not in buildings:
                aliases = by_outline.get(polygon_key(f['geometry']['coordinates']), [])
                if len(aliases) != 1:
                    raise ValueError(f'{slug}: detailed footprint absent from city: {key}')
                canonical = aliases[0]
                if key[:2] != canonical[:2]:
                    overlaps.append({'osm': f'{key[0]}/{key[1]}', 'canonicalOsm': f'{canonical[0]}/{canonical[1]}', 'centroid': list(key[2:]), 'keptIn': slug, 'reason': 'identical-exterior-way-relation-alias'})
                key = canonical
                f = buildings[key]
            if key in owners:
                if str(key[1]) in protected:
                    raise ValueError(f'{slug}: overlap would delete a registered replacement {key}')
                removed[slug] += 1
                overlaps.append({'osm': f'{key[0]}/{key[1]}', 'centroid': list(key[2:]), 'keptIn': owners[key], 'omittedFrom': slug})
            else:
                owners[key] = slug
                kept[slug].append(buildings[key])
    attach_landmark_parts(buildings, districts, owners, kept)
    # A draft overlay owns its complete source context while its individual
    # landmarks are refined. This does not publish a new ready district or
    # change the complete administrative denominator of its refinement target.
    for overlay in overlay_manifests(CITY):
        slug = overlay['id'].split('/')[-1]
        membership = overlay.get('sourceMembership', slug)
        kept[slug] = []
        styles_path = CITY / slug / 'building/references/style-overrides.json'
        if styles_path.exists():
            styles.update(read(styles_path).get('overrides', {}))
        for key, feature in buildings.items():
            if membership not in feature['properties'].get('sourceDistricts', []):
                continue
            if key in owners:
                removed[slug] += 1
                overlaps.append({'osm': f'{key[0]}/{key[1]}', 'centroid': list(key[2:]),
                                 'keptIn': owners[key], 'omittedFrom': slug,
                                 'reason': 'existing-context-ownership-preserved'})
            else:
                owners[key] = slug
                kept[slug].append(feature)
    return owners, kept, removed, overlaps, styles


def prepare_site_controls(raw, grids, buildings):
    """Retain existing model foundations without presenting them as surveyed DEM."""
    dem, ground, cover = grids
    o = midpoint(dem.bounds)
    enu = LocalENU(o['lon'], o['lat'])
    project = lambda xy: (xy-[enu.lon0, enu.lat0])*[enu.m_per_lon, -enu.m_per_lat]
    inverse = lambda xy: xy/[enu.m_per_lon, -enu.m_per_lat]+[enu.lon0, enu.lat0]
    by_id = {}
    for feature in buildings.values():
        p = feature['properties']
        if float(p.get('min_height') or 0) > 3:
            continue
        by_id.setdefault(str(p['osm_id']), []).append(shape(feature['geometry']))
    controls, missing = [], []
    for slug in (*DISTRICTS, *(o['id'].split('/')[-1] for o in overlay_manifests(CITY))):
        for lm in read(CITY/slug/'landmarks/registry.json')['landmarks']:
            if lm.get('category') == 'bridge' or lm.get('countsTowardBuildingCoverage') is False:
                continue
            base = lm.get('metroBaseAltM', lm.get('baseAltM'))
            if not isinstance(base, (int, float)):
                continue
            point = sh.Point(enu.to_xz(lm['lon'], lm['lat']))
            shapes = [sh.transform(g, project) for oid in lm.get('replacesOsmIds', [])
                      for g in by_id.get(str(oid).split('/')[-1], [])]
            # IDs may describe detached shells; a distant shell is never
            # flattened solely because it shares the same source ID.
            radius = max(150, min(700, float(lm.get('cutoutRadiusM') or 0)*2))
            shapes = [g for g in shapes if g.distance(point) < radius]
            if not shapes:
                missing.append({'district': slug, 'id': lm['id'], 'reason': 'No reviewed source replacement footprint; no radius-only terrain alteration'})
                continue
            polygon = sh.union_all(shapes)
            if not polygon.is_valid:
                polygon = sh.make_valid(polygon)
            polygon = sh.buffer(polygon, 1.0, join_style='mitre')
            controls.append({'id': lm['id'], 'district': slug, 'baseAltM': float(base),
                             'geometry': mapping(sh.transform(polygon, inverse)),
                             'sourceIds': lm.get('replacesOsmIds', [])})
    w,s,e,n=ground.bounds
    lons=np.linspace(w+(e-w)/(2*ground.w), e-(e-w)/(2*ground.w), ground.w)
    lats=np.linspace(n-(n-s)/(2*ground.h), s+(n-s)/(2*ground.h), ground.h)
    lon,lat=np.meshgrid(lons,lats)
    points=sh.points(np.column_stack(((lon.ravel()-enu.lon0)*enu.m_per_lon,
                                    -(lat.ravel()-enu.lat0)*enu.m_per_lat)))
    tree=sh.STRtree(points)
    original=ground.arr.ravel().astype(float)
    total=np.zeros(len(points)); weights=np.zeros(len(points))
    for control in controls:
        poly=sh.transform(shape(control['geometry']), project)
        ids=tree.query(poly,predicate='dwithin',distance=100.)
        dist=sh.distance(poly,points[ids])
        weight=np.clip(1-dist/100.,0,1)
        weight=weight*weight*(3-2*weight)
        total[ids]+=(control['baseAltM']-original[ids])*weight
        weights[ids]+=weight
    corrected=original+total/np.maximum(1.,weights)
    rec=read(raw/'raster/ground.json')
    rec['values']=corrected.reshape(ground.arr.shape).ravel().tolist()
    rec['processing']='Shared bare-ground estimate with original model foundation controls inside their actual source replacement polygons; smooth 100m neighbourhood blend. Not new surveyed elevations. Bridges excluded.'
    save(raw/'raster/ground-controlled.json',rec)
    save(raw/'site-grades.json',{'method': rec['processing'], 'controls': controls, 'pending': missing,
         'changedRasterSamples': int(np.count_nonzero(abs(corrected-original)>.001)),
         'maximumCorrectionM': float(abs(corrected-original).max())})
    print('Foundation controls',len(controls),'pending',len(missing),flush=True)
    return city_grids(raw)


def city_silhouettes(enu, features, *, district=None, tile_bounds=None):
    from hangzhou_west.silhouettes import fallback as west
    from hangzhou_shixin.silhouettes import fallback as shixin
    matches = list(filter(None, (west(enu, features),
                                 shixin(enu, features, district=district=='xiaoshan',
                                        tile_bounds=tile_bounds))))
    if not matches:
        return None
    sources, layers, heights = zip(*matches)
    return set.union(*sources), [layer for group in layers for layer in group], max(heights)


def compile_tile_buildings(tile, grids, styles, name, features):
    if not features:
        return {'buildingsLow': 0, 'heightSources': {}, 'maxHeightM': 0}, {'triangles': 0}, None
    dem, ground, cover = grids
    origin = midpoint(tile['bounds'])
    enu = MeshENU(origin['lon'], origin['lat'])
    out = CITY / 'metro' / tile['id']
    path = out / 'buildings' / name
    glb, _, summary = build_buildings_lods(
        path, None, features, dem, ground.arr, cover, enu, tile['bounds'],
        out / 'landmarks/registry.json', styles, region_cfg=BUILDING_CONFIG, low_only=True,
        landmark_silhouettes=city_silhouettes(enu, features, tile_bounds=tile['bounds'])
        if name == 'low.glb' else None,
        compact_indices=True)
    if summary['buildingsLow'] != len(features):
        raise ValueError(f"{tile['id']}: unexpected missing source footprints {summary['buildingsLow']} / {len(features)}")
    return summary, glb, path.relative_to(CITY).as_posix()


def refresh_tile_context(city, grids, buildings, owners, styles):
    from hangzhou_shixin.silhouettes import tile_sites
    # Rebuild the complement from its actual membership, even if one part
    # moved in and one moved out and the count happens to be unchanged.
    existing = {t['id']: t for t in city['contextTiles']}
    # Reviewed heights must also reach the full tile drawn before its high
    # district loads. Rebuild only tiles touched by those registrations.
    measured = {key for key, style in read(styles)['overrides'].items()
                if (style.get('reviewedLandmark') or style.get('supportingPart')) and style.get('heightSource')}
    for part in partition(city['bounds'], buildings, owners, [], [], cols=COLS, rows=ROWS):
        tile = existing[part['id']]
        stats = tile['stats']
        layers = tile['layers']['buildings']
        if len(part['buildings']) != stats['buildingsCount'] or part['bounds'] != tile['bounds']:
            raise ValueError(f"{part['id']}: source inventory or grid changed, run full build")
        if tile_sites(part['bounds']) or any(
                str(f['properties']['osm_id']).split('/')[-1] in measured for f in part['buildings']):
            full, glb, low = compile_tile_buildings(part, grids, styles, 'low.glb', part['buildings'])
            layers['low'] = low
            stats['triangles']['low'] = glb['triangles']
            stats.update(heightSources=full['heightSources'], maxBuildingHeightM=full['maxHeightM'])
            for name in ('silhouetteSourceCount', 'landmarkSilhouettes'):
                if name in full:
                    stats[name] = full[name]
                else:
                    stats.pop(name, None)
        if len(part['outside']) == len(part['buildings']):
            mid, triangles = layers['low'], stats['triangles']['low']
        else:
            _, glb, mid = compile_tile_buildings(part, grids, styles, 'mid.glb', part['outside'])
            triangles = glb['triangles']
        layers['mid'] = mid
        stats['contextBuildingsCount'] = len(part['outside'])
        stats['triangles']['mid'] = triangles


def compile_tile(tile, grids, styles, surface, controls, surface_only=False, site_exclusions=(), site_sampler=None):
    dem, ground, cover = grids
    origin=midpoint(tile['bounds'])
    enu=LocalENU(origin['lon'],origin['lat'])
    out=CITY/'metro'/tile['id']
    for name in ('terrain','water','roads','buildings'):
        (out/name).mkdir(parents=True,exist_ok=True)
    project=lambda xy:(xy-[enu.lon0,enu.lat0])*[enu.m_per_lon,-enu.m_per_lat]
    block=sh.box(*tile['bounds'])
    grades=[]
    for control in controls:
        geom=shape(control['geometry'])
        if not geom.intersects(block):
            continue
        local=sh.transform(geom,project)
        height=control['baseAltM']
        grades.append((local, lambda p,h=height: np.full(len(p),h)))
    exclusions = [sh.transform(shape(entry['geometry']), project) for entry in site_exclusions
                  if shape(entry['geometry']).intersects(block)]
    terrain=SimpleNamespace(bounds=tile['bounds'],sample=ground.sample)
    def seam_height(xz):
        ll = xz / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
        return site_sampler(ll[:, 0], ll[:, 1]) - enu.alt0
    _,_,water=build_banks(out,tile['water'],enu,terrain,cover,surface,simplify_m=0,
                           match_lod_edges=True,site_grades=grades,terrain_exclusions=exclusions,
                           terrain_seam_heights=seam_height if exclusions else None, compact_indices=True)
    if surface_only:
        return {'id':tile['id'],'waterTriangles':water['triangles']}
    from hangzhou_west.apron import road_settings
    road=None
    if tile['roads']:
        road=build_roads_glb(out/'roads/roads.glb',tile['roads'],dem,ground.arr,enu,tile['bounds'],
                             region_cfg=road_settings(tile['roads']), compact_indices=True)
    full, fg, low = compile_tile_buildings(tile, grids, styles, 'low.glb', tile['buildings'])
    if len(tile['outside']) == len(tile['buildings']):
        context, cg, mid = full, fg, low
    else:
        context, cg, mid = compile_tile_buildings(tile, grids, styles, 'mid.glb', tile['outside'])
    prefix=out.relative_to(CITY).as_posix()
    layers={'terrain':{lod:f'{prefix}/terrain/terrain-{lod}.glb' for lod in ('low','mid')},
            'buildings':{'low':low,'mid':mid}}
    if road:layers['roads']=f'{prefix}/roads/roads.glb'
    if water['bytes']:layers['water']=f'{prefix}/water/water.glb'
    stats={'inputFootprints':len(tile['buildings']),'buildingsCount':full['buildingsLow'],
           'contextBuildingsCount':context['buildingsLow'],'roadSegments':len(tile['roads']),
           'heightSources':full['heightSources'],'maxBuildingHeightM':full['maxHeightM'],
           'triangles':{'low':fg['triangles'],'mid':cg['triangles'],'roads':road['triangles'] if road else 0,'water':water['triangles']}}
    if full.get('silhouetteSourceCount'):
        stats.update({k: full[k] for k in ('silhouetteSourceCount', 'landmarkSilhouettes')})
    print(tile['id'],stats,flush=True)
    return {'id':tile['id'],'bounds':tile['bounds'],'origin':origin,'layers':layers,'stats':stats}


def fix_serialized_sliver_winding(path):
    """Orient only sub-centimetre-area flat slivers after float32 serialization.

    A 20m collinear roof edge can move across its neighbour by one float32
    unit. The original horizontal face normal remains authoritative. No
    positions, source polygons, visible surfaces or non-sliver faces change.
    """
    data=bytearray(path.read_bytes())
    length=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+length])
    def array(index):
        accessor=doc['accessors'][index]
        view=doc['bufferViews'][accessor['bufferView']]
        dtype=np.dtype({5126:'<f4', 5125:'<u4', 5123:'<u2'}[accessor['componentType']])
        return np.frombuffer(data,dtype=dtype,count=view['byteLength']//dtype.itemsize,
                    offset=28+length+view.get('byteOffset',0)+accessor.get('byteOffset',0)).reshape(accessor['count'],-1)
    corrected=[]
    for primitive in doc['meshes'][0]['primitives']:
        pos=array(primitive['attributes']['POSITION'])
        normals=array(primitive['attributes']['NORMAL'])
        indices=array(primitive['indices']).reshape(-1,3)
        points=pos[indices]
        faces=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
        bad=np.flatnonzero((np.einsum('ij,ikj->ik',faces,normals[indices])<0).any(axis=1))
        for face in bad:
            normal=normals[indices[face]]
            area=float(np.linalg.norm(faces[face]))/2
            if (area>=.01 or np.ptp(points[face,:,1])!=0 or
                not np.array_equal(normal,np.tile(normal[0],(3,1))) or
                not np.array_equal(abs(normal[0]),[0,1,0])):
                raise ValueError(f'{path}: non-sliver winding error must be fixed at source')
            corrected.append({'material':doc['materials'][primitive['material']]['name'],
                              'areaM2':area,'positions':points[face].astype(float).tolist()})
            indices[face,1],indices[face,2]=indices[face,2],indices[face,1]
    if corrected:path.write_bytes(data)
    return corrected


def compile_variants(raw, grids, districts, kept):
    dem, ground, cover = grids
    variants = {}
    winding = {}
    for slug, manifest in districts.items():
        origin = manifest['origin']
        out = CITY / 'metro/districts'
        out.mkdir(parents=True, exist_ok=True)
        config = read(raw.parent / slug / 'region-config.json')
        # kept is already filtered by the ownership pass. Do not clip it a
        # second time to the legacy crop and lose cross-boundary parts again.
        west, south, east, north = manifest['bounds']
        parts = [footprint(f) for f in kept[slug]
                 if not (west <= f['properties']['centroidLon'] <= east and
                         south <= f['properties']['centroidLat'] <= north)]
        enu = MeshENU(origin['lon'], origin['lat'])
        low, mid, stats = build_buildings_lods(out / f'{slug}-low.glb', out / f'{slug}-mid.glb', kept[slug],
             dem, ground.arr, cover, enu, dem.bounds,
             CITY / slug / 'landmarks/registry.json', CITY / slug / 'building/references/style-overrides.json',
             config, compact_indices=True, landmark_silhouettes=city_silhouettes(enu, kept[slug], district=slug))
        if stats['buildingsLow'] != len(kept[slug]):
            raise ValueError(f'{slug}: city overlay lost source footprints')
        variants[slug] = {'buildings': {lod: f'../metro/districts/{slug}-{lod}.glb' for lod in ('low', 'mid')},
                          'stats': {'buildingsCount': stats['buildingsLow'], 'buildingsMidCount': stats['buildingsMid'], 'landmarkCutouts': stats['landmarkCutouts']}}
        if stats.get('silhouetteSourceCount'):
            variants[slug]['stats'].update({k: stats[k] for k in ('silhouetteSourceCount','landmarkSilhouettes')})
        if parts:
            variants[slug]['crossBoundaryParts'] = [f'{k[0]}/{k[1]}' for k in parts]
        for lod in ('low', 'mid'):
            path = out / f'{slug}-{lod}.glb'
            corrections = fix_serialized_sliver_winding(path)
            if corrections:
                winding[path.relative_to(CITY).as_posix()] = corrections
        print('Overlay', slug, stats, flush=True)
    save(raw/'serialization-winding-audit.json', {'method': 'Swap only sub-0.01m2 horizontal float32 sliver indices to match the original common vertical face normal; all positions and other faces unchanged.', 'corrections': winding})
    return variants


def compile_city_overlays(raw, grids, kept):
    """Compile ordinary source context and exact hero cutouts for draft overlays."""
    dem, ground, cover = grids
    for overlay in overlay_manifests(CITY):
        slug = overlay['id'].split('/')[-1]
        folder = CITY / slug
        origin = overlay['origin']
        output = CITY / 'metro/overlays'
        output.mkdir(parents=True, exist_ok=True)
        low_path, mid_path = (output / f'{slug}-{lod}.glb' for lod in ('low', 'mid'))
        from hangzhou_west.silhouettes import fallback
        enu = MeshENU(origin['lon'], origin['lat'])
        _, _, stats = build_buildings_lods(
            low_path, mid_path, kept[slug], dem, ground.arr, cover,
            enu, overlay['bounds'], folder / overlay['layers']['landmarks'],
            folder / 'building/references/style-overrides.json', BUILDING_CONFIG,
            landmark_silhouettes=fallback(enu, kept[slug]) if slug == 'yuhang' else None,
            compact_indices=True)
        if stats['buildingsLow'] != len(kept[slug]):
            raise ValueError(f'{slug}: draft city overlay lost source footprints')
        corrections = {}
        for path in (low_path, mid_path):
            changed = fix_serialized_sliver_winding(path)
            if changed:
                corrections[path.relative_to(CITY).as_posix()] = changed
        overlay['layers']['buildings'] = {
            lod: f'../metro/overlays/{slug}-{lod}.glb' for lod in ('low', 'mid')}
        overlay['stats'].update({
            'buildingsCount': stats['buildingsLow'], 'buildingsMidCount': stats['buildingsMid'],
            'landmarkCutouts': stats['landmarkCutouts'], 'heightSources': stats['heightSources'],
            'maxBuildingHeightM': stats['maxHeightM'],
        })
        if stats.get('silhouetteSourceCount'):
            overlay['stats'].update({k: stats[k] for k in ('silhouetteSourceCount', 'landmarkSilhouettes')})
        overlay['sourceOwnership'] = {
            'sourceAdministrativeMembership': overlay.get('sourceMembership', slug),
            'ownedPolygonParts': len(kept[slug]),
            'rule': 'Preserve prior source owners; ordinary LoD2 context is not photographic refinement.',
        }
        overlay['serializationWindingCorrections'] = corrections
        save(folder / 'overlay.json', overlay)
        print('Draft city overlay', slug, stats, flush=True)
    return sync_city_overlays(CITY)


_WORKER = None

def initialize(raw):
    global _WORKER
    _WORKER = (city_grids(raw), HydraulicSurface(raw), read(raw/'site-grades.json')['controls'],
               terrain_exclusions(CITY), SiteSurfaceSampler(CITY))


def build_part(tile, styles, surface_only=False):
    grids, surface, controls, exclusions, site_sampler = _WORKER
    return compile_tile(tile, grids, styles, surface, controls, surface_only, exclusions, site_sampler)


def finalize(raw, districts, tiles, variants, owners, overlaps, removed, compact_context_colors=False):
    overlays = overlay_manifests(CITY)
    prior = read(CITY / 'metro.json') if (CITY / 'metro.json').exists() else {}
    encoding_enabled = compact_context_colors or prior.get('contextColourEncoding') == 'normalized-rgba8'
    if encoding_enabled:
        from compact_context_colors import compact_city_context
        compact_city_context(CITY, {'contextTiles': tiles, 'districtLayers': variants, 'landmarkOverlays': overlays})
    # Batch provenance must bind the final transport bytes, including optional
    # colour compaction. Photographic hero geometry is never compacted here.
    overlays = sync_city_overlays(CITY)
    totals, heights = Counter(), Counter()
    for tile in tiles:
        stats = tile['stats']
        totals.update({k: stats[k] for k in ('buildingsCount', 'contextBuildingsCount', 'inputFootprints')})
        heights.update(stats['heightSources'])
    counts = [m['stats'] for m in (*districts.values(), *overlays)]
    totals.update({'districtFootprints': len(owners), 'districtDuplicatesRemoved': sum(removed.values()),
                   'districtBuildingsMidCount': sum(v['stats']['buildingsMidCount'] for v in (*variants.values(), *overlays)),
                   'landmarksCount': sum(c['landmarksCount'] for c in counts),
                   'landmarkBuildingsCount': sum(c['landmarkBuildingsCount'] for c in counts),
                   'landmarkCutouts': sum(v['stats']['landmarkCutouts'] for v in (*variants.values(), *overlays)),
                   'recentPhotoVerifiedBuildingCount': sum(c.get('recentPhotoVerifiedBuildingCount', 0) for c in counts),
                   'recentPhotoVerifiedLandmarksCount': sum(c.get('recentPhotoVerifiedLandmarksCount', 0) for c in counts),
                   'legacyPhotoAuditPendingCount': sum(c.get('legacyPhotoAuditPendingCount', 0) for c in counts),
                   'proceduralLandmarksCount': sum(c.get('proceduralLandmarksCount', 0) for c in counts)})
    totals['siteSurfacesCount'] = sum(c.get('siteSurfacesCount', 0) for c in counts)
    if totals['buildingsCount'] != totals['contextBuildingsCount'] + len(owners):
        raise ValueError('City ownership and compiled inventory disagree')
    paths = {f'metro/districts/{slug}-{lod}.glb' for slug in variants for lod in ('low', 'mid')}
    for overlay in overlays:
        folder = CITY / overlay['id'].split('/')[-1]
        paths.update((folder / path).resolve().relative_to(CITY.resolve()).as_posix()
                     for path in overlay['layers'].get('buildings', {}).values() if path)
        if overlay['layers'].get('siteSurface'):
            paths.add((folder / overlay['layers']['siteSurface']).resolve().relative_to(CITY.resolve()).as_posix())
    for tile in tiles:
        for entry in tile['layers'].values():
            paths.update(p for p in (entry.values() if isinstance(entry, dict) else [entry]) if p)
    # Airport surface is independently audited and remains a single overlay.
    for slug, district in districts.items():
        if district['layers'].get('airfield'):
            paths.add(f'{slug}/{district["layers"]["airfield"]}')
    artifacts = {uri: {'bytes': (CITY / uri).stat().st_size, 'sha256': digest(CITY / uri)} for uri in sorted(paths)}
    core = districts['xiaoshan']
    sources = read(raw / 'source-audit.json')
    terrain_sources = read(raw / 'raster/provenance.json')
    osm = sources['source']
    attribution = [{'name': osm['name'], 'url': osm['url'], 'license': osm['license'], 'licenseUrl': osm['license_url'], 'notes': f"© OpenStreetMap contributors. Geofabrik timestamp {osm['timestamp']}. Full ten-extract union limited to the declared scene bounds; see metro/source-audit.json."}, terrain_sources['terrain'], core['attribution'][-1]]
    ledger = {'schemaVersion': 'theworld.metro-provenance/v1', 'compiler': 'pipeline/build_hangzhou_metro_context.py',
              'bounds': sources['bounds'], 'sources': sources['source'], 'terrainSources': terrain_sources, 'hydrology': {k:v for k,v in read(raw / 'hydrology.json').items() if k != 'features'},
              'inputSha256': {p: digest(raw / p) for p in ('osm.zip', 'raster/dem.json', 'raster/ground.json', 'raster/landcover.json', 'raster/ground-controlled.json', 'site-grades.json', 'hydraulic-surface.npz')},
              'method': 'Union all source administrative extracts by typed OSM ID and complete polygon. Keep every valid above-ground footprint in the declared scene bounds. Assign existing detailed footprints exactly once, retain all others in context. Reuse one terrain raster and one hydraulic surface across tiles; preserve each original landmark registry and photo quality grade.',
              'districtPriority': list(DISTRICTS), 'districtVariants': variants,
              'landmarkOverlays': overlays, 'excludedCopies': dict(removed),
              'excludedFootprints': overlaps, 'stats': dict(totals), 'artifacts': artifacts}
    save(CITY / 'metro/source-audit.json', sources)
    save(CITY / 'metro/site-grades.json', read(raw / 'site-grades.json'))
    save(CITY / 'metro/serialization-winding-audit.json', read(raw / 'serialization-winding-audit.json'))
    ledger['sourceAudit'] = {'file': 'metro/source-audit.json', 'sha256': digest(CITY / 'metro/source-audit.json')}
    ledger['foundationControls'] = {'file': 'metro/site-grades.json', 'sha256': digest(CITY / 'metro/site-grades.json')}
    if encoding_enabled:
        ledger['contextEncodingAudit'] = {'file': 'metro/context-color-encoding.json',
                                          'sha256': digest(CITY / 'metro/context-color-encoding.json')}
    save(CITY / 'metro/provenance.json', ledger)
    bounds = sources['bounds']
    manifest = {'schemaVersion': 'theworld.metro/v1', 'id': CITY.as_posix(), 'adcode': '330100',
         'name': '杭州市 · 连续城区', 'nameEn': 'Hangzhou Continuous Urban Scene',
         'description': '统一加载余杭、萧山、西湖及相邻城区的真实 OSM 建筑、地形、路网和水系。此范围为声明矩形内的连续城区，不代表整个杭州市行政域。',
         'buildId': 'metro-' + digest(CITY / 'metro/provenance.json')[:12],
         **({'contextColourEncoding': 'normalized-rgba8'} if encoding_enabled else {}),
         'origin': midpoint(bounds), 'bounds': bounds,
         'coordinateSystem': {**core['coordinateSystem'], 'verticalDatum': terrain_sources['terrain']['verticalDatum']},
         'tileGrid': {'cols': COLS, 'rows': ROWS}, 'waterLevelM': 4.15, 'waterModel': ledger['hydrology'],
         'lighting': core.get('lighting', {}), 'spawnPoints': core['spawnPoints'],
         'streaming': {'radiusM': 12500, 'districtRadiusM': 12500, 'maxTiles': 6, 'maxDistricts': 4},
         'districts': [m['id'] for m in districts.values()], 'districtLayers': variants,
         'landmarkOverlays': overlays,
         'contextTiles': tiles, 'refinementBacklog': 'refinement-backlog.json', 'provenance': 'metro/provenance.json', 'license': core['license'], 'attribution': attribution,
         'stats': {**totals, 'heightSources': dict(heights),
            'cityBuildingLandmarkRatio': totals['recentPhotoVerifiedBuildingCount'] / max(1, totals['buildingsCount']),
            'detailedBuildingLandmarkRatio': totals['recentPhotoVerifiedBuildingCount'] / max(1, len(owners)),
            'maxBuildingHeightM': max(t['stats']['maxBuildingHeightM'] for t in tiles),
            'contextBytes': sum(a['bytes'] for a in artifacts.values())}}
    save(CITY / 'metro.json', manifest)
    export_metro(CITY)
    return manifest


def verify_hangzhou():
    """Validate actual serialized geometry, retaining the existing 1mm seam gate.

    The same geometric boundary can contain several coincident representations
    from land, bank skirts and river bed. Cardinality is not geometry: compare
    every original point in both directions, including all mixed LOD edges.
    Never discard or round points before measuring the maximum gap.
    """
    manifest=read(CITY/'metro.json')
    ledger=read(CITY/manifest['provenance'])
    if ledger.get('contextEncodingAudit'):
        from compact_context_colors import verify_compaction_audit
        print('Context colour proof:', verify_compaction_audit(CITY, ledger['contextEncodingAudit']), flush=True)
    anchor=manifest['origin']
    city=LocalENU(anchor['lon'],anchor['lat'])
    surfaces={}; triangles=0; context=0; overlays=0; site_surface_glbs=0
    site_surface_paths = {(CITY / overlay['id'].split('/')[-1] / overlay['layers']['siteSurface']).resolve()
                          for overlay in manifest.get('landmarkOverlays', []) if overlay['layers'].get('siteSurface')}
    for uri,record in ledger['artifacts'].items():
        path=CITY/uri
        if not uri.startswith('metro/'):
            if path.resolve() in site_surface_paths:
                _, count = inspect_mesh(path, record)
                triangles += count
                site_surface_glbs += 1
                continue
            if path.stat().st_size!=record['bytes'] or digest(path)!=record['sha256']:
                raise ValueError(f'{uri}: stale transport-overlay provenance')
            overlays+=1
            continue
        positions,count=inspect_mesh(path,record)
        context+=1; triangles+=count
        if '/terrain/' in uri or '/water/' in uri:
            surfaces[uri]=positions.astype(float)
    edges={}
    for tile in manifest['contextTiles']:
        origin,layers=tile['origin'],tile['layers']
        local=LocalENU(origin['lon'],origin['lat'])
        ox,oz=city.to_xz(local.lon0,local.lat0)
        scale=[city.m_per_lon/local.m_per_lon,1,city.m_per_lat/local.m_per_lat]
        w,s,e,n=tile['bounds']
        for kind,uri in {**layers['terrain'],'water':layers.get('water')}.items():
            points=surfaces[uri]*scale+[ox,0,oz] if uri else np.empty((0,3))
            for side,segment in enumerate(((w,s,w,n),(w,s,e,s),(e,s,e,n),(w,n,e,n))):
                axis=0 if side%2==0 else 2
                boundary=city.to_xz(*segment[:2])[axis//2]
                edge=np.unique(points[abs(points[:,axis]-boundary)<.001],axis=0)
                edges.setdefault((kind,segment),[]).append(edge)
    for (kind,segment),sides in list(edges.items()):
        if kind=='low' and len(sides)==2:
            mid=edges['mid',segment]
            edges['low-mid',segment]=[sides[0],mid[1]]
            edges['mid-low',segment]=[mid[0],sides[1]]
    checks=[]; max_gap=0.
    for (kind,segment),sides in edges.items():
        if len(sides)==1:
            continue
        if len(sides)!=2:
            raise ValueError('More than two geometric owners of a tile edge')
        a,b=sides
        if bool(len(a))!=bool(len(b)) or (kind!='water' and not len(a)):
            raise ValueError(f'{kind} {segment}: missing geometric edge')
        gap=0.
        if len(a):
            distances=np.linalg.norm(a[:,None]-b[None,:],axis=2)
            gap=float(max(distances.min(axis=0).max(),distances.min(axis=1).max()))
            if gap>.001:
                raise ValueError(f'{kind} {segment}: serialized seam exceeds 1mm ({gap}m)')
        checks.append({'kind':kind,'segment':segment,'originalPointCounts':[len(a),len(b)],'maxGapM':gap})
        max_gap=max(max_gap,gap)
    expected=5*(COLS*(ROWS-1)+ROWS*(COLS-1))
    if len(checks)!=expected:
        raise ValueError(f'Missing shared edges: {len(checks)} / {expected}')
    result={'schemaVersion':'theworld.hangzhou-geometry-audit/v1','method':'Validate SHA-256, static GLB indices, finite attributes, normalized normals, nondegenerate triangles and consistent winding. Compare EVERY original serialized boundary point bidirectionally in city ENU without rounding or dropping near-coincident representations. Low/low, mid/mid, both low/mid directions and water retain the existing 0.001m Hausdorff gate.',
            'contextGlbs':context,'transportOverlays':overlays,'siteSurfaceGlbs':site_surface_glbs,'triangles':triangles,
            'sharedEdgesChecked':len(checks),'maximumGapM':max_gap,'maximumAllowedGapM':.001,
            'differentRepresentationCounts':sum(a['originalPointCounts'][0]!=a['originalPointCounts'][1] for a in checks),
            'edges':checks}
    if any(overlay.get('siteSurfaces') for overlay in manifest.get('landmarkOverlays', [])):
        result['siteSurfaceSeams'] = audit_site_surface_seams(CITY, manifest)
    save(CITY/'metro/geometry-audit.json',result)
    print(f"Verified {context} context GLBs + {site_surface_glbs} site-surface GLBs, {triangles:,} triangles, {len(checks)} shared edges; largest mismatch {max_gap*1000:.4f}mm (gate 1mm). Verified {overlays} transport overlay hashes.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=RAW)
    parser.add_argument('--jobs', type=int, default=3)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--rebuild-surfaces', action='store_true', help='Rebuild terrain and water while retaining audited building and road geometry')
    parser.add_argument('--rebuild-overlays', action='store_true', help='Rebuild existing detail ownership meshes and refresh metadata without rebuilding terrain tiles')
    parser.add_argument('--refresh-metadata', action='store_true', help='Refresh hashes and photo counts after independent landmark audits, without rebuilding geometry')
    parser.add_argument('--compact-context-colors', action='store_true', help='Optionally encode only context RGB as normalized RGBA8, preserving every geometry byte')
    args = parser.parse_args()
    if args.verify:
        return verify_hangzhou()
    from hangzhou_shixin.sites import SITES, validate_sites
    raw = args.raw
    districts = {slug: read(CITY / slug / 'manifest.json') for slug in DISTRICTS}
    if args.refresh_metadata or args.rebuild_overlays or args.rebuild_surfaces:
        old = read(CITY / 'metro.json')
        if ({o['id'] for o in overlay_manifests(CITY)} !=
                {o['id'] for o in old.get('landmarkOverlays', [])}):
            raise ValueError('Adding/removing a city landmark overlay requires a full context ownership rebuild')
        ledger = read(CITY / 'metro/provenance.json')
        owners = {i: True for i in range(old['stats']['districtFootprints'])}
        if args.rebuild_overlays:
            with zipfile.ZipFile(raw / 'osm.zip') as archive:
                features = layer(archive, 'building')['features']
                validate_sites(features, layer(archive, 'road')['features'], SITES)
            buildings = {footprint(f): f for f in features}
            owners, kept, removed, overlaps, styles = ownership(buildings, districts)
            ledger['excludedFootprints'], ledger['excludedCopies'] = overlaps, removed
            grids = city_grids(raw)
            save(raw / 'district-styles.json', {'overrides': styles})
            refresh_tile_context(old, grids, buildings, owners, raw / 'district-styles.json')
            old['districtLayers'] = compile_variants(raw, grids, districts, kept)
            compile_city_overlays(raw, grids, kept)
        if args.rebuild_surfaces:
            bodies = read(raw / 'hydrology.json')['features']
            current_grids = city_grids(raw)
            compile_site_surfaces(CITY, current_grids[1], bodies, HydraulicSurface(raw), current_grids[2])
            parts = partition(old['bounds'], {}, {}, [], bodies, cols=COLS, rows=ROWS)
            with ProcessPoolExecutor(max_workers=args.jobs, initializer=initialize, initargs=(raw,)) as pool:
                results = [pool.submit(build_part,t,None,True) for t in parts]
                for task in results:
                    print('Rebuilt surface',task.result(),flush=True)
        finalize(raw, districts, old['contextTiles'], old['districtLayers'], owners,
                 ledger['excludedFootprints'], Counter(ledger['excludedCopies']), args.compact_context_colors)
        return
    grids = raster_grids(raw)
    with zipfile.ZipFile(raw / 'osm.zip') as archive:
        buildings_fc = layer(archive, 'building')
        roads = layer(archive, 'road')['features']
        validate_sites(buildings_fc['features'], roads, SITES)
        water = layer(archive, 'water')['features'] + layer(archive, 'channel')['features']
    buildings = {footprint(f): f for f in buildings_fc['features']}
    if len(buildings) != len(buildings_fc['features']):
        raise ValueError('Duplicate source footprints')
    owners, kept, removed, overlaps, styles = ownership(buildings, districts)
    style_path = raw / 'district-styles.json'
    save(style_path, {'overrides': styles})
    grids = prepare_site_controls(raw, grids, buildings)
    variants = compile_variants(raw, grids, districts, kept)
    compile_city_overlays(raw, grids, kept)
    water = prepare_hydrology(raw, grids, water)
    compile_site_surfaces(CITY, grids[1], water, HydraulicSurface(raw), grids[2])
    parts = partition(grids[0].bounds, buildings, owners, roads, water, cols=COLS, rows=ROWS)
    with ProcessPoolExecutor(max_workers=args.jobs, initializer=initialize, initargs=(raw,)) as pool:
        pending = [pool.submit(build_part, t, style_path) for t in parts]
        tiles = [task.result() for task in pending]
    manifest = finalize(raw, districts, tiles, variants, owners, overlaps, removed, args.compact_context_colors)
    print(json.dumps(manifest['stats'], ensure_ascii=False, indent=2), flush=True)
    verify_hangzhou()


if __name__ == '__main__':
    main()
