#!/usr/bin/env python3
"""Rebuild independently photographed buildings along Shixin Road in Hangzhou.

Run from the repository root with the same Hangzhou source grids as build_region.
Only registered building files and building-only context are written. The npm
postbuild hook refreshes the city mesh and provenance too. When using this file
directly, run npm run postbuild:hangzhou:shixin before viewing the whole city.
"""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import zipfile

import numpy as np

from build_region import (RasterGrid, LocalENU, _ground_at_lonlat, build_buildings_lods,
                          compute_bare_ground, compute_water_elevation_field)
from build_hangzhou_metro_context import layer
from hangzhou_shixin.profiles import SOURCES, mapped
from hangzhou_shixin import agriculture, hemeijia
from hangzhou_shixin.silhouettes import fallback
from hangzhou_shixin.sites import SITES, validate_sites
from hangzhou_shixin.reviews import definitions, photo_list
from photo_quality import reviewed_photo_set
from sync_building_provenance import inspect_glb_provenance, write_json

DISTRICT = Path('asia/china/zhejiang/hangzhou/xiaoshan')
SOURCE = Path('raw-sources/hangzhou/xiaoshan')
GENERATOR = 'pipeline/build_hangzhou_shixin.py'
MODES = ['daily', 'asian_games', 'golden_gala', 'cyber_pulse']


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def typed(key):
    return SOURCES[key]['kind']+'/'+key


def geometry_stats(path):
    data = path.read_bytes()
    n = struct.unpack_from('<I', data, 12)[0]
    gltf = json.loads(data[20:20+n])
    pos = [gltf['accessors'][p['attributes']['POSITION']]
           for mesh in gltf['meshes'] for p in mesh['primitives']]
    lo = np.min([a['min'] for a in pos], axis=0)
    hi = np.max([a['max'] for a in pos], axis=0)
    if not -3 <= lo[1] <= -2:
        raise ValueError(f'{path}: invalid foundation {lo[1]}')
    radial = np.maximum(-lo, hi)
    return round(float(hi[1]), 3), float(np.ceil(np.hypot(*radial[[0, 2]])))


def positions(spec, old, dem, ground):
    if not spec.keys:
        site = SITES[spec.id]
        if (spec.height >= 100 or spec.rank is not None or not spec.photos or
                old and old.get('replacesOsmIds')):
            raise ValueError(f'{spec.id}: check source and independent scale drawing')
        return (*site.pivot, site.grade)
    if spec.district_grade is not None and spec.city_grade is None:
        raise ValueError(f'{spec.id}: record both terrain samples')
    if old:
        if str(spec.oid) not in map(str, old['replacesOsmIds']):
            raise ValueError(f'{spec.id}: source changed')
        base = old['baseAltM'] if spec.district_grade is None else spec.district_grade
        return old['lon'], old['lat'], base
    ring = SOURCES[str(spec.oid)]['ringE7']
    lon, lat = np.mean(ring, axis=0)*1e-7
    base = spec.district_grade
    if base is None:
        base = _ground_at_lonlat(dem, ground, lon, lat)
    return round(float(lon), 9), round(float(lat), 9), round(float(base), 2)


def split_compounds(rows, items):
    """Move legacy compound entries only when all their ways are claimed once.

    A partial rebuild must never leave an empty lot or let another landmark
    take over a building. Only explicitly reviewed groups can migrate.
    """
    mall = rows.get(agriculture.PODIUM)
    if mall and set(mall['replacesOsmIds']) == {str(agriculture.BASE), str(agriculture.EAST)}:
        keys = {str(k) for k in (agriculture.BASE, *agriculture.WINGS)}
        selected = {s.id:s.keys for s in items if keys.intersection(s.keys)}
        expected = {agriculture.PODIUM: (str(agriculture.BASE),),
                    **{v:(str(k),) for k,v in agriculture.NAMES.items()}}
        if selected and selected != expected:
            raise ValueError('The initial Agriculture split needs its podium and all three towers')
        if selected:
            if mall.get('photoVerified') or mall.get('qualityTier') != 'procedural-footprint':
                raise ValueError('Review the previous Agriculture model before separating its towers')
            # Retain the public landmark id of the original street address.
            mall['replacesOsmIds'] = [str(agriculture.BASE)]
    legacy = 'nuode-wealth-center'
    keys = {'581869889', '581869890', '1020171745'}
    old = rows.get(legacy)
    if not old or set(map(str, old['replacesOsmIds'])) != keys:
        return
    selected = [s for s in items if keys.intersection(s.keys)]
    if not selected:
        return
    if ({s.id: s.keys for s in selected} != {
            legacy: ('581869889',),
            'nuode-wealth-center-nw': ('581869890',),
            'nuode-wealth-podium': ('1020171745',)}):
        raise ValueError('The initial Nuode split must include both towers and their podium')
    # Recompute each pivot from its own way and discard the group audit.
    del rows[legacy]


def join_hemeijia(rows, items):
    """Migrate the old second mass only with No. 1's complete two-way model."""
    west, east = hemeijia.identity(27), hemeijia.identity(26)
    old = rows.get(west)
    if not old or not any(s.id == east for s in items):
        return
    key = str(hemeijia.WEST_WING)
    if (not any(s.id == east and s.keys == (str(hemeijia.EAST_WING), key) for s in items)
            or old.get('replacesOsmIds') != [key]
            or old.get('qualityTier') != 'procedural-footprint'
            or old.get('photoVerified') or old.get('tallBuildingRank')):
        raise ValueError('Review Hemeijia 1 west before combining the two wings')
    del rows[west]


def focus_span(spec, model):
    """Width in metres at the camera target, including perspective and a small margin.

    A radius around a long diagonal plan can pull the camera behind another
    building on phones. Project the actual local vertices onto the authored
    sightline and keep the orbit pivot in the middle of the image.
    """
    yaw, pitch, distance = spec.focus
    a, b = np.deg2rad([yaw, pitch])
    points = np.concatenate([p for skin in model.layers.values() for p in skin.positions])
    x, y, z = points.T
    side = x*np.cos(a) - z*np.sin(a)
    depth = (x*np.sin(a) + z*np.cos(a))*np.cos(b) + (y-spec.height*.5)*np.sin(b)
    if distance <= depth.max():
        raise ValueError(f'{spec.id}: viewpoint intersects the facade')
    width = 2*np.max(np.abs(side) * distance / (distance - depth))
    # Wide podia need a centre crop on a phone. Pulling back to fit a
    # whole block crosses the opposite tower (e.g. the GEC south shaft).
    # Cap the protected span at the authored distance on a 390x844 screen.
    portrait = 2 * distance * (390/844) * np.tan(np.deg2rad(46/2))
    return int(min(np.ceil(width*1.065), np.floor(portrait)))


def register(spec, row, location, folder, license_text):
    lon, lat, base = location
    output = folder/'landmarks'/f'{spec.id}.glb'
    site = SITES[spec.id] if not spec.keys else None
    source = site.ring if site else mapped(spec.oid, lon, lat)
    model = spec.make(source)
    model.export(output, rotation=np.eye(3))
    stats = inspect_glb_provenance(output)
    top, radius = geometry_stats(output)
    reviewed = bool(spec.photos)
    if (stats['primitives'] > 16 or stats['bytes'] > 8*1024*1024 or
            stats['triangles'] > 160_000 or
            reviewed and stats['triangles'] < (25_000 if spec.height >= 100 else 5_000)
            or abs(top-spec.height) > .5):
        raise ValueError(f'{spec.id}: budget or height {top} / {stats}')
    yaw, pitch, distance = spec.focus
    record = dict(row or {})
    record.pop('audit', None)
    record.update(id=spec.id, name=spec.name, nameEn=spec.en, category=spec.category,
                  file=f'landmarks/{spec.id}.glb', lon=lon, lat=lat, baseAltM=base,
                  yawDeg=0, scale=1, cutoutRadiusM=0, replacesOsmIds=list(spec.keys),
                  heightM=spec.height, floors=spec.floors, description=spec.description,
                  descriptionEn=spec.description_en, author='TheWorld Contributors',
                  license=license_text, generator=GENERATOR, stats=stats,
                  extentRadiusM=radius, triangles=stats['triangles'], bytes=stats['bytes'],
                  qualityTier='photo-reviewed' if reviewed else 'procedural-footprint',
                  photoVerified=reviewed, focusDistanceM=distance, focusPitchDeg=pitch,
                  focusSpanM=focus_span(spec,model),
                  focusYawDeg=yaw, sourceFootprintCount=len(spec.keys), heightSource=spec.urls[0],
                  countsTowardBuildingCoverage=spec.independent,
                  constructionStatus=spec.status)
    if spec.rank is not None:
        if not reviewed or spec.height < 100 or not spec.independent:
            raise ValueError(f'Not an independently verified tower: {spec.id}')
        record.update(tallBuildingRank=spec.rank, independentBuildingId='hz-xs-'+str(spec.oid))
    if spec.estimated:
        record['heightEstimated'] = True
    if spec.city_grade is not None:
        record['metroBaseAltM'] = spec.city_grade
    if site:
        record.update(independentBuildingId='hz-xs-'+spec.id, cutoutRadiusM=.25,
                      metroBaseAltM=site.city_grade, footprintSource='photo-estimate',
                      heightEstimated=True)
    audit = dict(
        officialName=spec.name, officialNameEn=spec.en, architect=spec.architect,
        architecturalHeightM=spec.height, modelMaximumY=top, floors=spec.floors,
        structuralSystem=spec.structure, keyFeaturesVerified=spec.facts,
        referenceSources=[*spec.urls, *('https://www.openstreetmap.org/'+typed(k) for k in spec.keys)],
        modelAssumptions=spec.assumptions, recentPhotoVerified=reviewed,
        photoReviewDate=spec.photo_review_date, photoReferences=photo_list(spec.photos),
        supplementaryReferences=photo_list(spec.additional),
        coordinateAudit=dict(sourceDistrict='xiaoshan', sourceOsmIds=list(spec.keys),
                             pivotWGS84=[lon, lat], baseAltM=base, yawDeg=0,
                             method='保留原 OSM 平面与城市轴向，按地区 DEM 定位。仅按已核对的源轮廓编号替换，不用半径挖去邻楼。'),
        constructionStatus=spec.status, nightLighting=dict(signature=spec.night, supportedModes=MODES),
        materialIds=sorted(set(stats['materialSlots'])))
    if spec.estimated:
        audit['heightEstimated'] = True
    if spec.city_grade is not None:
        audit['coordinateAudit'].update(metroBaseAltM=spec.city_grade,
            metroMethod='城市模式按建筑中心在已有城市地形中模上的高程落地。分区模式沿用地区基准。')
    if spec.district_grade is not None:
        audit['coordinateAudit']['method'] = (
            '保留原 OSM 轴线与定位，分别按同一投影点采样独立地区和杭州全城的中模地形。仅替换所列源轮廓。')
    if site:
        audit['referenceSources'].extend(site.urls)
        audit['coordinateAudit'].update(site.audit)
    if reviewed:
        if not reviewed_photo_set(audit, date.fromisoformat(spec.photo_review_date)):
            raise ValueError(f'Invalid photographed exterior evidence for {spec.id}')
        audit['photoReviewedSha256'] = stats['sha256']
    return record, audit


def tall_inventory(items, manifest):
    path = DISTRICT/'building/tall-building-inventory.json'
    inventory = read(path) if path.exists() else {
        'schemaVersion': 'theworld.tall-building-inventory/v1', 'regionId': manifest['id'],
        'status': 'in-progress', 'screeningComplete': False, 'thresholdM': 100,
        'scope': '市心路沿线分批核验的独立高楼。序号为稳定索引，未列项目仍须核对。裙房和物理相连的同一栋建筑不重复计算。',
        'buildings': [],
    }
    existing = {r['landmarkId']: r for r in inventory['buildings']}
    for s in items:
        if s.rank is None:
            continue
        existing[s.id] = dict(rank=s.rank, district='xiaoshan', name=s.name,
                              heightM=s.height, heightUrl=s.urls[0], sourceIds=[typed(k) for k in s.keys],
                              landmarkId=s.id, reviewStatus='verified-recent',
                              constructionStatus=s.status, notes=s.assumptions[0])
        if s.estimated:
            existing[s.id]['heightEstimated'] = True
    if len({r['rank'] for r in existing.values()}) != len(existing):
        raise ValueError('Duplicate tall-building rank')
    inventory.update(buildings=sorted(existing.values(), key=lambda r: r['rank']), count=len(existing))
    write_json(path, inventory)


def check_shapes(features, items):
    lookup = {str(f['properties']['osm_id']): f for f in features}
    for spec in items:
        for key in spec.keys:
            f = lookup[key]
            pts = np.asarray(f['geometry']['coordinates'][0][:-1])*1e7
            if (SOURCES[key]['kind'] != f['properties']['osm_type']
                    or not np.array_equal(SOURCES[key]['ringE7'], np.rint(pts))):
                raise ValueError(f'Outline {key} changed. Inspect the source before rebuilding.')


def stage_heights(folder, items):
    """Use the same documented heights for a tower before its GLB is streamed."""
    path = Path('building/references/style-overrides.json')
    data = read(DISTRICT/path)
    overrides = data['overrides']
    for spec in items:
        if not spec.keys:
            continue
        # Nested outlines can describe a lower annex. The taller parent
        # height must not reappear in the far view or during LOD changes.
        for oid, height in {spec.oid: spec.height, **spec.part_heights}.items():
            key = str(oid)
            if key not in spec.keys:
                raise ValueError(f'{key} does not belong to {spec.id}')
            profile = 'modern_curtain_tower' if height >= 100 else 'commercial_mall'
            record = overrides.setdefault(key, dict(osmId=key, archetype=profile))
            if spec.category == 'residential':
                record['archetype'] = 'residential_balcony_tower'
            record.update(name=spec.name, heightM=height, heightSource=spec.urls[0])
            record.pop('supportingPart', None)
            if spec.photos:
                record['reviewedLandmark'] = spec.id
            else:
                record.pop('reviewedLandmark', None)
                if not spec.independent:
                    record['supportingPart'] = spec.id
    data['summary'].update(totalOverrides=len(overrides),
                           byArchetype=dict(Counter(s['archetype'] for s in overrides.values())))
    (folder/path).parent.mkdir(parents=True, exist_ok=True)
    write_json(folder/path, data)


def recompile(folder, registry, manifest, features, dem, ground, lc):
    """Use the standard district compiler and exact replacement IDs. No radius cut."""
    origin = manifest['origin']
    low, mid = (folder/'buildings'/s for s in ('low.glb', 'mid.glb'))
    enu = LocalENU(origin['lon'], origin['lat'])
    b_low, b_mid, summary = build_buildings_lods(
        low, mid, features, dem, ground, lc, enu,
        list(dem.bounds), folder/'landmarks/registry.json',
        folder/'building/references/style-overrides.json', region_cfg=read(SOURCE/'region-config.json'),
        landmark_silhouettes=fallback(enu, features, registry, district=True))
    stats = manifest['stats']
    if (summary['buildingsLow'] != stats['buildingsCount'] or
            summary['buildingsMid']+summary['landmarkCutouts'] != stats['buildingsCount']):
        raise ValueError('Unbalanced source coverage')
    count = sum(lm.get('countsTowardBuildingCoverage') is not False and
                lm.get('category', '').lower() not in {'bridge', 'ship', 'vessel', 'sculpture'}
                for lm in registry['landmarks'])
    stats.update(buildingsMidCount=summary['buildingsMid'], landmarkCutouts=summary['landmarkCutouts'],
                 landmarkBuildingsCount=count,
                 landmarksCount=len(registry['landmarks']), heightSources=summary['heightSources'],
                 buildingArchetypes=summary['archetypes'],
                 unmodeledOver100mCount=summary['unmodeledOver100mCount'])
    for key in ('bytes', 'triangles'):
        stats[key]['buildingsMid'] = b_mid[key]
    stats.update({key: summary[key] for key in ('silhouetteSourceCount', 'landmarkSilhouettes')})
    stats['triangles']['buildingsLow'] = b_low['triangles']
    stats['bytes']['buildingsLow'] = b_low['bytes']
    h = sha256(mid.read_bytes())
    h.update(low.read_bytes())
    h.update((folder/'landmarks/registry.json').read_bytes())
    manifest['buildId'] = 'shixin-'+h.hexdigest()[:12]
    print('Building counts', summary['buildingsLow'], summary['buildingsMid'], summary['landmarkCutouts'])


def build(only=()):
    items = [s for s in definitions() if not only or s.id in only]
    if not items or set(only).difference(s.id for s in items):
        raise ValueError('Unrecognised landmark id')
    manifest = read(DISTRICT/'manifest.json')
    registry = read(DISTRICT/'landmarks/registry.json')
    rows = {r['id']: r for r in registry['landmarks']}
    license_text = rows['hz-tall-xiaoshan-009-581811453']['license']
    lc = RasterGrid(read(SOURCE/'landcover.json'))
    dem = RasterGrid(read(SOURCE/'dem.json'))
    ground = compute_bare_ground(dem, lc, compute_water_elevation_field(dem, lc))
    with zipfile.ZipFile(SOURCE/'osm.zip') as zf:
        features = layer(zf, 'building')['features']
        sites = [s.id for s in definitions() if not s.keys]
        validate_sites(features, layer(zf,'road')['features'], sites)
    check_shapes(features, items)
    split_compounds(rows, items)
    join_hemeijia(rows, items)
    owners = {str(key).split('/')[-1]: r['id'] for r in rows.values()
              for key in r.get('replacesOsmIds', [])}
    for item in items:
        for key in item.keys:
            if owners.setdefault(key, item.id) != item.id:
                raise ValueError(f'Source {key} already belongs to {owners[key]}')
    audits = {}
    # Keep GLB URI depth identical to the real district when staging.
    # BuildingIndex also keys envelope aliases by the city and district
    # directory names (including Bodi C's nested source). Keep both names.
    with TemporaryDirectory(dir=SOURCE.parent) as tmp:
        folder = Path(tmp)/'hangzhou'/'xiaoshan'
        # build_region reads cross-boundary replacement IDs from its sibling
        # registries. Preserve this context in the staging directory.
        for sibling in DISTRICT.parent.glob('*/landmarks/registry.json'):
            if sibling.parent.parent != DISTRICT:
                copy = folder.parent/sibling.relative_to(DISTRICT.parent)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(sibling.read_bytes())
        for layer_name in ('landmarks', 'buildings'):
            (folder/layer_name).mkdir(parents=True)
        for item in items:
            old = rows.get(item.id)
            location = positions(item, old, dem, ground)
            rows[item.id], audits[item.id] = register(item, old, location, folder, license_text)
        registry['landmarks'] = list(rows.values())
        write_json(folder/'landmarks/registry.json', registry)
        stage_heights(folder, items)
        recompile(folder, registry, manifest, features, dem, ground, lc)
        tall_inventory(items, manifest)
        for item in items:
            name = rows[item.id]['file']
            (folder/name).replace(DISTRICT/name)
            path = DISTRICT/'building'/(item.id+'.json')
            dossier = read(path) if path.exists() else {}
            dossier['architecturalAudit'] = audits[item.id]
            write_json(path, dossier)
        for rel in ('buildings/low.glb', 'buildings/mid.glb', 'building/references/style-overrides.json'):
            (folder/rel).replace(DISTRICT/rel)
        write_json(DISTRICT/'landmarks/registry.json', registry)
        write_json(DISTRICT/'manifest.json', manifest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ids', nargs='*', help='Optional registered ids. Default is the entire reviewed set.')
    build(parser.parse_args().ids)
