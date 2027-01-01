#!/usr/bin/env python3
"""Build the two Hangzhou ensembles without requiring a network connection.

The candidate directory and the installed assets have the same relative
material depth. A build is always allowed, installation is restricted to
the file hashes that passed the recorded visual review.
"""
import argparse
from pathlib import Path
import shutil

from hangzhou_west.geometry import ROOT, REGION, CENTRES, wgs
from hangzhou_west.models import ASSETS, RANKED, anchor, build
from hangzhou_west.evidence import EFC, UAD, MZA, AMERICA, HEIGHT_URL, REVIEW, audit, registration
from sync_building_provenance import inspect_glb_provenance
from sync_city_landmark_overlays import read, save

OUT = ROOT / 'raw-sources/hangzhou/yuhang/west-hub-2027/stage/release'
AUX = 'aux-hangzhou-future-center-tower'
SCRIPT = 'pipeline/refine_yuhang_corridor_2027.py'
LICENCE = 'TheWorld-Reciprocal-1.0 (Non-Commercial Default / >=50%-City Commercial Grant)'


def entry(key, model):
    a = ASSETS[key]
    lon, lat, grade = anchor(key)
    distance, pitch, yaw = a.view
    item = dict(id=a.slug, name=a.cn, nameEn=a.en, category=a.category,
                file=f'landmarks/{a.slug}.glb', lon=lon, lat=lat, baseAltM=grade,
                yawDeg=0, scale=1, cutoutRadiusM=0 if a.osm else .25,
                replacesOsmIds=list(a.osm), heightM=a.height, floors=a.floors,
                author='TheWorld Contributors', generator=SCRIPT, license=LICENCE,
                qualityTier='photo-reviewed', countsTowardBuildingCoverage=a.counts,
                stats={k: model[k] for k in ['vertices', 'triangles', 'primitives', 'textures', 'bytes', 'sha256']},
                focusDistanceM=distance, focusPitchDeg=pitch, focusYawDeg=yaw)
    if a.counts:
        item['independentBuildingId'] = (f'YH-18-F09/{key}' if key in CENTRES else f'osm-way-{a.osm[0]}')
    if key in RANKED:
        item.update(tallBuildingRank=RANKED.index(key)+1,
                    towerPartId=item['independentBuildingId'] if key in CENTRES else f'way/{a.osm[0]}')
    if key in CENTRES:
        item['sitePlan'] = registration(key)
    # Frame the pair across the open plaza, and look along Jingxing Road
    # from the south. Keep the physical anchors on the surveyed outlines.
    if key in ('A', 'B'):
        item['focusLon'], item['focusLat'] = wgs(32 if key == 'A' else -48, 221)
    if key == 'live':
        item.update(focusLon=119.997358824, focusLat=30.282844237)
    if key == 'T7':
        item['heightEstimated'] = True
    return item


def amend_inventory(items, inventory):
    rows = {r['landmarkId']: r for r in inventory['buildings']}
    aux = rows.pop(AUX)
    for item in items.values():
        rows.pop(item['id'], None)
    result = []
    for i, key in enumerate(RANKED, 1):
        if key == 'AUX':
            result.append(dict(aux, rank=i))
            continue
        item = items[key]
        row = dict(rank=i, district='yuhang', name=item['name'], heightM=item['heightM'],
                   heightUrl=HEIGHT_URL[key], sourceIds=[f'way/{oid}' for oid in item['replacesOsmIds']],
                   landmarkId=item['id'], reviewStatus='confirmed-height-and-recent-exterior-photo',
                   notes=audit(key)['modelAssumptions'][0])
        if key in CENTRES:
            row.update(sitePlan=registration(key))
        result.append(row)
    if rows:
        raise ValueError('New inventory entries require a merged ranking before installation')
    inventory.update(count=len(result), buildings=result)
    inventory['heightEstimatesForReview'] = [
        {'sourceId': 'way/641923496', 'landmarkId': ASSETS['T7'].slug, 'modelHeightM': ASSETS['T7'].height,
         'note': '43 层可查。屋面高度按长焦照片估算，未取得工程标高，不参与已确认建筑高度排名。'}]
    return inventory


def amend_styles(styles):
    # Keep unreviewed buildings as source geometry. Change only the palette
    # where the identity of the glass envelope follows the published plan.
    for k, link in [('T6', UAD), ('T2', UAD), ('T4', MZA), ('T5', AMERICA)]:
        a = ASSETS[k]
        oid = str(a.osm[0])
        styles['overrides'][oid] = dict(
            osmId=oid, name=a.cn, heightM=a.height, heightSource='Architectural project record',
            reference=link, archetype='modern_curtain_tower',
            facadeMaterial='mat_glass_curtain_sky', roofMaterial='mat_concrete_architectural',
            rationale=audit(k)['modelAssumptions'][0])
    for oid, name, family in [('1527147976', '澳洲中心北楼', 'sky'),
                              ('641923476', 'EFC T3', 'teal'), ('641923484', 'EFC T1', 'sky')]:
        styles['overrides'][oid] = dict(
            osmId=oid, name=name, reference=EFC, archetype='modern_curtain_tower',
            facadeMaterial='mat_glass_curtain_'+family, roofMaterial='mat_concrete_architectural',
            rationale='建筑分栋图及项目实景辅助选材，保留原轮廓和推算高度，不计近期实拍精模。')
    return styles


def install(items):
    reg = REGION / 'landmarks/registry.json'
    inventory = REGION / 'building/tall-building-inventory.json'
    styles = REGION / 'building/references/style-overrides.json'
    registry = read(reg)
    changes = {row['id']: row for row in items.values()}
    for index, item in enumerate(registry['landmarks']):
        if item['id'] in changes:
            registry['landmarks'][index] = changes.pop(item['id'])
        elif item['id'] == AUX:
            item['tallBuildingRank'] = RANKED.index('AUX')+1
    registry['landmarks'].extend(changes.values())
    new_inventory = amend_inventory(items, read(inventory))
    new_styles = amend_styles(read(styles))
    for key, item in items.items():
        name = item['id']
        src = OUT / (name+'.glb')
        target = REGION / item['file']
        if not target.is_file() or target.read_bytes() != src.read_bytes():
            shutil.copyfile(src, target)
        path = REGION / 'building' / (name+'.json')
        rec = read(path) if path.is_file() else {}
        rec['architecturalAudit'] = audit(key)
        save(path, rec)
    save(reg, registry)
    save(inventory, new_inventory)
    save(styles, new_styles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--install', action='store_true', help='Install reviewed files and update the overlay')
    mode.add_argument('--verify', action='store_true', help='Require byte-identical checked-in models')
    args = parser.parse_args()
    items, unapproved = {}, []
    for key, a in ASSETS.items():
        path = OUT / (a.slug+'.glb')
        stats = build(key).export(path)
        if stats['bytes'] > 8_000_000 or stats['triangles'] > 160_000 or stats['primitives'] > 16:
            raise ValueError(f'{key} exceeds a single-asset budget')
        if a.counts and a.height >= 100 and stats['triangles'] < 25_000:
            raise ValueError(f'{key} is below the detail threshold')
        if stats['sha256'] != REVIEW['reviewedModels'].get(key):
            unapproved.append(key)
        items[key] = entry(key, stats)
        if args.verify:
            target = REGION / items[key]['file']
            if inspect_glb_provenance(target)['sha256'] != stats['sha256']:
                raise ValueError(f'Stale landmark binary {target}')
    if unapproved:
        print('Pending visual review:', ', '.join(unapproved))
        if args.install or args.verify:
            raise ValueError('Review the changed geometry and its architectural references first')
    if args.install:
        install(items)
    if args.verify:
        existing = {i['id']: i for i in read(REGION/'landmarks/registry.json')['landmarks']}
        for key, item in items.items():
            dossier = read(REGION/'building'/(item['id']+'.json'))
            if existing[item['id']] != item or dossier['architecturalAudit'] != audit(key):
                raise ValueError(f'Stale registry or visual review for {key}')
    print(f'{len(items)} models, {sum(a.counts for a in ASSETS.values())} independent buildings')


if __name__ == '__main__':
    main()
