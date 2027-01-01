#!/usr/bin/env python3
"""Plan Yuhang's genuine 10% refinement work along mapped Wenyi West Road.

This reads the complete accepted city inventory. Buffer selection only orders
work; it never changes the full Yuhang denominator or certifies photographs.
Requires NumPy and Shapely >=2.1, as the metropolitan compiler does.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import LocalENU
from hangzhou_reviewed_towers import reviewed_towers


ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / 'asia/china/zhejiang/hangzhou'
RAW = ROOT / 'raw-sources/hangzhou/metro'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(value):
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(m|metres|meters|ft|feet|\x27)?',
                         str(value or '').strip().lower())
    if not match:
        return None
    return round(float(match[1]) * (.3048 if match[2] in ('ft', 'feet', "'") else 1), 3)


def source_id(props):
    return f"{props['osm_type']}/{props['osm_id']}"


def registration_map(city):
    """Read reported quality only. An audit is not a fresh photo certificate."""
    matches = defaultdict(list)
    registrations = []
    for path in sorted(city.glob('*/landmarks/registry.json')):
        storage = path.parent.parent
        for entry in read(path).get('landmarks', []):
            dossier = storage / 'building' / (entry['id'] + '.json')
            record = read(dossier) if dossier.exists() else {}
            audit = record.get('architecturalAudit', {})
            row = {
                'id': entry['id'], 'name': entry.get('name'),
                'storagePath': (storage.relative_to(city) / entry['file']).as_posix(),
                'reportedQualityStatus': record.get('qualityStatus', 'unreviewed'),
                'reportedRecentPhotoVerified': bool(audit.get('recentPhotoVerified')),
                'countsTowardBuildingCoverage': entry.get('countsTowardBuildingCoverage', True),
            }
            # Some older registries use untyped numeric IDs. A numeric match
            # alone is for review. Use the physical identity for quota credit.
            identity = entry.get('independentBuildingId')
            if identity:
                row['independentBuildingId'] = identity
            ids = [str(oid).split('/')[-1] for oid in entry.get('replacesOsmIds', [])]
            registrations.append((row, ids))
            for oid in ids:
                matches[oid].append(row)
    return matches, registrations


def plan(raw, city, review_date):
    archive = raw / 'osm.zip'
    audit = read(raw / 'source-audit.json')
    if digest(archive) != audit['osmZipSha256']:
        raise ValueError('Prepared OSM archive differs from its source audit')
    with zipfile.ZipFile(archive) as stream:
        def layer(name):
            return json.loads(stream.read(f'hangzhou/{name}.geojson'))['features']
        roads = [f for f in layer('road') if '文一西路' in f['properties'].get('name', '')]
        buildings = [f for f in layer('building')
                     if 'yuhang' in f['properties'].get('sourceDistricts', [])]
    if not roads or not buildings:
        raise ValueError('Complete Yuhang buildings and mapped Wenyi West Road are required')
    enu = LocalENU(120.0, 30.29)
    def project(points):
        return (points - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]
    road_shapes = sh.transform([shape(f['geometry']) for f in roads], project)
    centreline = sh.union_all(road_shapes)
    shapes = sh.transform([shape(f['geometry']) for f in buildings], project)
    distances = sh.distance(shapes, centreline)
    matches, registrations = registration_map(city)
    reviewed = {slug: tower for slug, tower in reviewed_towers(city).items()
                if tower['district'] == 'yuhang'}
    confirmed = {sid: tower for tower in reviewed.values() for sid in tower.get('sourceIds', [])}
    site_plans = {slug: tower['sitePlan'] for slug, tower in reviewed.items() if tower.get('sitePlan')}
    rows = []
    for feature, polygon, distance in zip(buildings, shapes, distances):
        props = feature['properties']
        height, levels = measure(props.get('height')), measure(props.get('building:levels'))
        floor_height = 3.8 if props.get('building') in ('commercial', 'office', 'retail', 'hotel') else 3.2
        estimate = round(levels * floor_height, 3) if levels else None
        tall_candidate = max(height or 0, estimate or 0) >= 100
        sid = source_id(props)
        names = props.get('name') or ''
        explicitly_requested = (any(word in names for word in ('万达', '奥克斯', '阿里巴巴', '天元', '杭州西站', '欧美金融城'))
                                or any(r['id'].startswith(('hangzhou-west-', 'efc-'))
                                       for r in matches.get(str(props['osm_id']), [])))
        row = {
            'sourceId': sid, 'sourcePolygonPart': props.get('sourcePolygonPart', 0),
            'sourceUrl': 'https://www.openstreetmap.org/' + sid,
            'name': props.get('name'),
            'centroid': [props['centroidLon'], props['centroidLat']],
            'sourceDistricts': props['sourceDistricts'],
            'distanceToMappedRoadM': round(float(distance), 3),
            'footprintAreaM2': round(float(polygon.area), 3),
            'buildingType': props.get('building'), 'buildingPart': props.get('building:part'),
            'sourceHeightTag': props.get('height'), 'sourceHeightM': height,
            'sourceLevelsTag': props.get('building:levels'), 'sourceLevels': levels,
            'levelsHeightEstimateM': estimate, 'assumedFloorHeightM': floor_height,
            'is100mSourceCandidate': tall_candidate,
            'independentArchitecturalHeightStatus': 'pending-physical-tower-and-height-verification',
            'priorityBand': ('frontage-500m' if distance <= 500 else
                             'skyline-1000m' if distance <= 1000 else
                             'approach-1500m' if distance <= 1500 else 'remaining-yuhang'),
            'userNamedSourceMatch': explicitly_requested,
            'registrationMatches': matches.get(str(props['osm_id']), []),
            'sourceIdMatchDoesNotProveIndependentBuilding': True,
            'numericReplacementIdMatchRequiresTypeReview': bool(matches.get(str(props['osm_id']))),
        }
        if sid in confirmed:
            tower = confirmed[sid]
            row.update(independentArchitecturalHeightStatus='confirmed-height-citation-and-independent-recent-model',
                       verifiedArchitecturalHeightM=tower['heightM'], heightCitation=tower['heightUrl'],
                       numericReplacementIdMatchRequiresTypeReview=False)
        rows.append(row)
    priority = {'frontage-500m': 0, 'skyline-1000m': 1, 'approach-1500m': 2, 'remaining-yuhang': 3}
    rows.sort(key=lambda r: (not r['userNamedSourceMatch'],
                             not r['is100mSourceCandidate'], priority[r['priorityBand']],
                             r['distanceToMappedRoadM'], r['sourceId'], r['sourcePolygonPart']))
    for i, row in enumerate(rows, 1):
        row['researchPriorityRank'] = i
    keys = [(r['sourceId'], r['sourcePolygonPart']) for r in rows]
    if len(set(keys)) != len(rows):
        raise ValueError('Duplicate source polygon part in the refinement plan')
    yuhang_ids = {source_id(f['properties']) for f in buildings}
    recent = []
    seen = set()
    for r, ids in registrations:
        physical = r.get('independentBuildingId')
        if (not physical or r['reportedQualityStatus'] != 'verified-recent'
                or not r['reportedRecentPhotoVerified'] or not r['countsTowardBuildingCoverage']):
            continue
        typed = physical.removeprefix('osm-').replace('-', '/', 1)
        if r['id'] not in site_plans and (typed not in yuhang_ids or typed.split('/')[-1] not in ids):
            continue
        if physical in seen:
            raise ValueError(f'Repeated physical building in Yuhang: {physical}')
        seen.add(physical)
        recent.append(r)
    unique_ids = len({r['sourceId'] for r in rows})
    target = math.ceil(len(rows) * .10)
    bands = {}
    for radius in (500, 1000, 1500):
        selected = [r for r in rows if r['distanceToMappedRoadM'] <= radius]
        bands[str(radius)] = {
            'radiusM': radius, 'sourcePolygonParts': len(selected),
            'uniqueTypedSourceIds': len({r['sourceId'] for r in selected}),
            'source100mCandidatePolygonParts': sum(r['is100mSourceCandidate'] for r in selected),
            'source100mCandidateTypedIds': sorted({r['sourceId'] for r in selected if r['is100mSourceCandidate']}),
        }
    source_lines = {'type': 'FeatureCollection', 'attribution': '© OpenStreetMap contributors',
                    'license': 'ODbL-1.0', 'features': roads}
    return {
        'schemaVersion': 'theworld.yuhang-refinement-plan/v1',
        'id': 'asia/china/zhejiang/hangzhou', 'productionUnit': 'hangzhou-city',
        'reviewDate': review_date, 'source': audit['source'],
        'sourceArchiveSha256': digest(archive),
        'policy': {
            'targetRecentPhotoVerifiedBuildingRatio': .10,
            'denominator': 'Complete accepted Yuhang source inventory, including footprints replaced by landmarks. Corridor selection orders research and modeling only.',
            'numerator': 'Distinct independent physical buildings with a complete recent-photo architectural audit and LoD3 geometry. A source-ID match, campus group, polygon part or arbitrary subdivision is not an independent building certificate.',
            'allConfirmed100mBuildingsRequired': True,
            'allRepresentativeBuildingsRequired': True,
            'nonBuildingHeritageStructuresCountTowardBuildingQuota': False,
            'corridorDistanceMethod': 'Shortest planar distance from the actual building polygon to the union of named OSM Wenyi West Road ways, in fixed ENU meters. Includes mapped main carriageways, named tunnel and named service frontage; no invented straight corridor line.',
            'heightMethod': 'Explicit OSM tags and floor estimates are screening candidates only. Floor estimates use 3.8m for commercial/office/retail/hotel, 3.2m otherwise. No architectural height is certified by this script.',
            'licensing': 'OSM ODbL source geometry; no reference photograph pixels enter models.',
        },
        'quota': {
            'fullYuhangSourcePolygonParts': len(rows),
            'fullYuhangUniqueTypedSourceBuildingIds': unique_ids,
            'requiredDistinctVerifiedBuildingsAt10Percent': target,
            'conservativeSourceIdDenominatorTargetAt10Percent': math.ceil(unique_ids * .10),
            'reportedRecentPhotoVerifiedBuildingAssets': len(recent),
            'ofWhichRegisteredByDimensionedSitePlan': len(site_plans),
            'reportedVerifiedAssetsToSourcePolygonPartsRatio': round(len(recent) / len(rows), 9),
            'remainingDistinctVerifiedBuildings': max(0, target - len(recent)),
            'targetMet': len(recent) >= target,
            'reportedAssetsAreNotIndependentBuildingCertification': True,
            'status': ('reported-count-met-pending-independent-building-audit' if len(recent) >= target
                       else 'pending-distinct-building-evidence-and-refinement'),
        },
        'mappedRoad': {
            'name': '文一西路', 'typedSourceWays': len(roads),
            'wayNames': dict(sorted(Counter(r['properties'].get('name') for r in roads).items())),
            'wgs84Bounds': [round(float(x), 8) for x in sh.total_bounds([shape(f['geometry']) for f in roads])],
            'note': 'Carriageway line lengths are not added to claim a road route length; parallel lanes and levels are retained as mapped.',
            'sourceLines': source_lines,
        },
        'corridorBands': bands,
        'primaryCorridor': {'name': '文一西路', 'radiusM': 500,
                            'sourcePolygonParts': bands['500']['sourcePolygonParts'],
                            'skylineReviewRadiusM': 1000,
                            'skyline100mSourceCandidateTypedIds': bands['1000']['source100mCandidateTypedIds']},
        'allYuhang100mSourceCandidateTypedIds': sorted({r['sourceId'] for r in rows if r['is100mSourceCandidate']}),
        'userNamedPriorities': [
            {'id': 'liangzhu-ancient-city', 'name': '瓶窑镇良渚古城遗址', 'countsTowardBuildingCoverage': False, 'scope': 'Existing site earthworks, remains and independently identified present-day visitor buildings; do not reconstruct imagined ancient palaces or count earthworks as buildings.'},
            {'id': 'cangqian-wanda-former-aux', 'name': '余杭万达广场（原奥克斯）', 'scope': 'Verify the actual future-science-city mall, not another Wanda branch.'},
            {'id': 'alibaba-xixi-campus', 'name': '阿里巴巴西溪园区', 'scope': 'Research independent buildings and shared podiums in the Xixi campus; do not substitute the Binjiang campus.'},
            {'id': 'tianyuan-school', 'name': '天元公学', 'scope': 'All three campuses on Qianxuesen Road, at West Station and at Hemu. Audit independent teaching buildings separately.'},
            {'id': 'west-station-south', 'name': '杭州西站、云门与云门中心', 'scope': 'Station and gate use mapped buildings. Four independent towers use dimensioned site plans. Keep platforms, approaches and terraces separate.'},
            {'id': 'efc', 'name': '欧美金融城', 'scope': 'Separate office towers, residential towers and the retail galleries above Jingxing Road.'},
        ],
        'registeredTowerPlansWithoutOsmBuildings': site_plans,
        'reportedRecentAssets': recent,
        'priorityBuildingInventory': rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', type=Path, default=RAW)
    parser.add_argument('--city-dir', type=Path, default=CITY)
    parser.add_argument('--output', type=Path, default=CITY / 'yuhang-refinement-plan.json')
    parser.add_argument('--review-date', default=date.today().isoformat())
    parser.add_argument('--check', '--verify', action='store_true')
    args = parser.parse_args()
    result = plan(args.raw_dir, args.city_dir, args.review_date)
    if args.check:
        if read(args.output) != result:
            raise ValueError('Refinement plan is stale; regenerate after source or registration changes')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'quota': result['quota'], 'corridorBands': result['corridorBands']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
