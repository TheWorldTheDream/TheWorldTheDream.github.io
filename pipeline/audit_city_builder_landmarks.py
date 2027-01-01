#!/usr/bin/env python3
"""Audit actual glTF geometry and photographic evidence in the seven city builds.

This read-only command reports evidence gaps, duplicate OSM claims and budget
violations. A URL to an OSM feature or a photo category is a research lead;
the audit never promotes it to a verified photograph.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct

REPO = Path(__file__).resolve().parents[1]
CITY_PATHS = {
    'suzhou': 'asia/china/jiangsu/suzhou',
    'shenzhen': 'asia/china/guangdong/shenzhen',
    'xian': 'asia/china/shaanxi/xian',
    'hong-kong': 'asia/china/hong-kong/hong-kong',
    'guangzhou': 'asia/china/guangdong/guangzhou',
    'macau': 'asia/china/macau/macau',
    'zhuhai': 'asia/china/guangdong/zhuhai',
}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def measure_glb(path):
    with path.open('rb') as stream:
        magic, version, size, json_size, chunk_type = struct.unpack('<5I', stream.read(20))
        if magic != 0x46546c67 or version != 2 or chunk_type != 0x4e4f534a:
            raise ValueError(f'Invalid GLB header: {path}')
        data = json.loads(stream.read(json_size))
    tris = primitives = 0
    minimum = float('inf')
    maximum = float('-inf')
    for mesh in data.get('meshes', []):
        for primitive in mesh['primitives']:
            primitives += 1
            positions = data['accessors'][primitive['attributes']['POSITION']]
            minimum = min(minimum, positions['min'][1])
            maximum = max(maximum, positions['max'][1])
            if primitive.get('mode', 4) != 4:
                raise ValueError(f'Unexpected primitive mode in {path}')
            indices = data['accessors'][primitive['indices']] if 'indices' in primitive else positions
            tris += indices['count'] // 3
    return {'triangles': tris, 'primitives': primitives, 'bytes': size, 'minY': minimum, 'maxY': maximum}


def specific_photo_hint(ref):
    urls = ' '.join(str(ref.get(k, '')) for k in ('photoUrl', 'source', 'sourceUrl', 'descriptionUrl', 'thumbUrl')).lower()
    return ('/wiki/file:' in urls or '/special:filepath/' in urls or any(ext in urls for ext in ('.jpg', '.jpeg', '.png', '.webp', '.tif')))


def audit_city(city):
    result = Counter()
    entries = []
    claims = defaultdict(list)
    districts = []
    for registry in sorted((REPO / CITY_PATHS[city]).glob('*/landmarks/registry.json')):
        region = registry.parent.parent
        records = read_json(registry)['landmarks']
        stats = read_json(region / 'manifest.json')['stats']
        district_counts = Counter(buildings=stats['buildingsCount'])
        for record in records:
            landmark = record['id']
            geometry = measure_glb(region / record['file'])
            stored_audit = record.get('audit', {})
            dossier = region / 'building' / f'{landmark}.json'
            if dossier.exists():
                stored_audit = read_json(dossier).get('architecturalAudit', stored_audit)
            refs = stored_audit.get('photoReferences', [])
            has_specific_photo = any(specific_photo_hint(ref) for ref in refs)
            procedural = 'city_builder_common.py' in record.get('generator', '')
            counts = record.get('countsTowardBuildingCoverage', True) is not False
            tall = record.get('heightM', 0) >= 100 and counts
            # Explicit verified status is required to count a photographic audit;
            # a concrete file link itself remains only a candidate for inspection.
            photo_verified = record.get('photoVerified') is True and has_specific_photo
            minimum_recommended = geometry['triangles'] >= 25000
            row = {'district': region.name, 'id': landmark, 'name': record['name'], 'heightM': record.get('heightM'),
                   'counts': counts, 'procedural': procedural, 'specificPhotoHint': has_specific_photo,
                   'photoVerified': photo_verified, 'claimedOsmIds': record.get('replacesOsmIds', []), **geometry}
            entries.append(row)
            district_counts['registered'] += 1
            district_counts['registeredBuildings'] += counts
            district_counts['procedural'] += procedural
            district_counts['specificPhotoHint'] += has_specific_photo
            district_counts['photoVerified'] += photo_verified
            district_counts['under5000'] += geometry['triangles'] < 5000
            district_counts['under25000'] += not minimum_recommended
            district_counts['tallCandidates'] += tall
            district_counts['tallUnder25000'] += tall and not minimum_recommended
            district_counts['overSize'] += geometry['bytes'] > 8 * 1024 ** 2
            district_counts['overPrimitives'] += geometry['primitives'] > 16
            district_counts['overTriangles'] += geometry['triangles'] > 160000
            district_counts['heightDeviationOver2M'] += abs(geometry['maxY'] - record.get('heightM', geometry['maxY'])) > 2
            district_counts['triangleFieldMismatch'] += record.get('triangles', geometry['triangles']) != geometry['triangles']
            district_counts['bytes'] += geometry['bytes']
            for oid in record.get('replacesOsmIds', []):
                claims[str(oid)].append({'district': region.name, 'id': landmark, 'name': record['name']})
        result.update(district_counts)
        districts.append({'district': region.name, **district_counts})
    duplicates = {key: ids for key, ids in claims.items() if len(ids) > 1}
    result['repeatedIdClaims'] = len(duplicates)
    return {'summary': dict(result), 'districts': districts, 'repeatedOsmIdClaims': duplicates, 'entries': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cities', nargs='*', choices=list(CITY_PATHS), default=None)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = {city: audit_city(city) for city in (args.cities or CITY_PATHS)}
    for city, audit in report.items():
        print(city, json.dumps(audit['summary'], ensure_ascii=False))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
