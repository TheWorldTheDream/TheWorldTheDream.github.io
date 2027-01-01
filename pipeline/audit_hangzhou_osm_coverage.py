#!/usr/bin/env python3
"""Compare the Hangzhou scene with its pinned, deduplicated OSM inventory.

Run after prepare_hangzhou_metro_sources.py and the metropolitan build.
--check verifies the published report without rewriting it.
"""
import argparse
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

CITY = Path('asia/china/zhejiang/hangzhou')
RAW = Path('raw-sources/hangzhou/metro')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(raw=RAW, city=CITY):
    source = read(raw/'source-audit.json')
    if digest(raw/'osm.zip') != source['osmZipSha256']:
        raise ValueError('OSM source archive no longer matches the preparation audit')
    with zipfile.ZipFile(raw/'osm.zip') as z:
        features = json.loads(z.read('hangzhou/building.geojson'))['features']
    keys = [(f['properties']['osm_type'], f['properties']['osm_id'],
             f['properties']['centroidLon'], f['properties']['centroidLat']) for f in features]
    if len(keys) != len(set(keys)) or len(keys) != source['retainedBuildingPolygonParts']:
        raise ValueError('Repeated or missing source polygon parts in the prepared archive')
    per_district = {}
    for slug, counts in source['sourceDistrictMemberships'].items():
        kept = [f for f in features if slug in f['properties']['sourceDistricts']]
        exclusions = [r for r in source['exclusions'] if slug in r['sourceDistricts']]
        per_district[slug] = {
            'rawBuildingMemberships': counts.get('building', 0),
            'retainedBuildingPolygonParts': len(kept),
            'retainedUniqueSourceBuildingIds': len({(f['properties']['osm_type'], f['properties']['osm_id']) for f in kept}),
            'excludedPolygonPartsByReason': dict(Counter(r['reason'] for r in exclusions)),
            'allSourceCentroidsInsideSceneBounds': not any(r['reason'] == 'outside-declared-scene-bounds' for r in exclusions),
        }
    overlays = {}
    landmark_overlays = {}
    for folder in sorted(city.iterdir()):
        path = folder/'manifest.json'
        if not path.exists():
            continue
        m = read(path)
        stats = m['stats']
        total, verified = stats['buildingsCount'], stats.get('recentPhotoVerifiedBuildingCount', 0)
        overlays[folder.name] = {'bounds': m['bounds'], 'sourceBuildingPolygonParts': total,
                                 'registeredBuildingLandmarks': stats.get('landmarkBuildingsCount', 0),
                                 'recentPhotoVerifiedBuildings': verified,
                                 'recentPhotoVerifiedRatio': round(verified/total, 8) if total else 0,
                                 'notes': 'Existing detailed overlay extent; not the whole administrative district or a scene denominator.'}
    for path in sorted(city.glob('*/overlay.json')):
        m = read(path)
        stats = m['stats']
        landmark_overlays[path.parent.name] = {
            'ownedSourceBuildingPolygonParts': stats.get('buildingsCount', 0),
            'registeredBuildingLandmarks': stats.get('landmarkBuildingsCount', 0),
            'recentPhotoVerifiedBuildings': stats.get('recentPhotoVerifiedBuildingCount', 0),
            'refinement': m['refinement'],
            'notes': 'In-progress city landmark overlay; ordinary LoD2 buildings do not count as refined landmarks.',
        }
    focus = {}
    for slug, name in (('yuhang', '余杭'), ('xiaoshan', '萧山'), ('xihu', '西湖')):
        audit_row = per_district[slug]
        focus[slug] = {
            'nameZh': name,
            'sourceAdministrativeMemberships': audit_row['rawBuildingMemberships'],
            'retainedScenePolygonPartsWithThisMembership': audit_row['retainedBuildingPolygonParts'],
            'retainedUniqueSourceIdsWithThisMembership': audit_row['retainedUniqueSourceBuildingIds'],
            'outsideSceneBoundsPolygonParts': audit_row['excludedPolygonPartsByReason'].get('outside-declared-scene-bounds', 0),
            'previousDetailedOverlayPolygonParts': overlays.get(slug, {}).get('sourceBuildingPolygonParts', 0),
            'notesZh': '按行政区来源归属核对覆盖，同一跨界要素可能归属多区；三项数量不得相加为全城总量。既有详细覆盖层与全域背景范围不同。',
        }
    total = source['retainedBuildingPolygonParts']
    old_verified = sum(m['recentPhotoVerifiedBuildings'] for m in overlays.values())
    verified = old_verified + sum(m['recentPhotoVerifiedBuildings'] for m in landmark_overlays.values())
    result = {'schemaVersion': 'theworld.building-coverage/v1',
              'scene': {'name': '杭州', 'bounds': source['bounds'],
                        'fullHangzhouAdministrativeExtent': False,
                        'completeSourceCoverageDistricts': [s for s in ('xiaoshan', 'xihu', 'yuhang')
                                                             if per_district[s]['allSourceCentroidsInsideSceneBounds']],
                        'notes': 'Continuous Hangzhou scene covering all source building centroids in Xiaoshan, Xihu and Yuhang. Ten source extracts are deduplicated; parts outside the declared rectangle remain explicitly excluded. Fuyang, Linan and other outer districts are not claimed complete.'},
              'source': source['source'],
              'inventory': {'tenDistrictUniqueSourceBuildingIds': source['uniqueSourceFeatures']['building'],
                            'tenDistrictSourcePolygonParts': source['uniqueSourceBuildingPolygonParts'],
                            'retainedSceneBuildingPolygonParts': total,
                            'retainedSceneUniqueSourceBuildingIds': source['retainedUniqueSourceBuildingIds'],
                            'excludedPolygonPartsByReason': source['exclusionCounts'],
                            'randomSampling': False, 'overviewFeatureCap': None,
                            'notes': 'One OSM multipolygon can contain multiple detached shells; source IDs, polygon parts and actual independent buildings are distinct counts.'},
              'sourceDistrictMembershipAudit': per_district,
              'focusAreaSourceCoverage': focus,
              'detailedOverlays': overlays,
              'landmarkOverlays': landmark_overlays,
              'refinement': {'recentPhotoVerifiedBuildingsInExistingOverlays': old_verified,
                             'recentPhotoVerifiedBuildingsIncludingLandmarkOverlays': verified,
                             'metropolitanContextRatio': round(verified/total, 8) if total else 0,
                             'detailedRatiosAreReportedPerExistingOverlay': True,
                             'newDetailedRegionPublished': False,
                             'notes': 'Procedural context and grandfathered registrations do not certify current photographs. New detailed coverage remains subject to the 5% release gate and all confirmed ≥100 m / representative-building requirements.'},
              'evidence': {'preparedOsmSha256': source['osmZipSha256'],
                           'sourceDistrictSha256': source['inputSha256'],
                           'preparationCompiler': 'pipeline/prepare_hangzhou_metro_sources.py',
                           'coverageAudit': 'pipeline/audit_hangzhou_osm_coverage.py'}}
    metro_path = city/'metro.json'
    if metro_path.exists():
        metro = read(metro_path)
        if metro['bounds'] != source['bounds']:
            raise ValueError('Published scene bounds differ from the source inventory')
        tiles = metro.get('contextTiles', [])
        actual = sum(t['stats']['buildingsCount'] for t in tiles)
        if actual != total:
            raise ValueError(f'Scene output has {actual} buildings, expected {total} retained polygon parts')
        result['buildVerification'] = {'status': 'passed', 'renderedLowBuildingPolygonParts': actual,
                                       'contextTiles': len(tiles), 'metroBuildId': metro['buildId'],
                                       'metroManifestSha256': digest(metro_path)}
    else:
        result['buildVerification'] = {'status': 'source-prepared-build-pending'}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw-dir', type=Path, default=RAW)
    p.add_argument('--city-dir', type=Path, default=CITY)
    p.add_argument('--output', type=Path)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    output = a.output or a.city_dir/'building-coverage-report.json'
    report = audit(a.raw_dir, a.city_dir)
    if a.check:
        if read(output) != report:
            raise ValueError(f'Stale coverage report: run {Path(__file__).name}')
    else:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    print(json.dumps({'buildVerification': report['buildVerification'], 'inventory': report['inventory']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
