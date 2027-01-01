#!/usr/bin/env python3
"""Maintain provenance for in-progress landmark overlays in a unified city.

An overlay.json is deliberately not a region manifest and is not a catalog
publication. It can own complete procedural context while each individual
landmark is researched and reviewed. Only verified recent independent buildings
contribute to its declared refinement target.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

SCHEMA = 'theworld.landmark-overlay/v1'
QUALITY_FIELDS = ('recentPhotoVerifiedLandmarksCount', 'recentPhotoVerifiedBuildingCount',
                  'legacyPhotoAuditPendingCount', 'proceduralLandmarksCount')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        path.write_text(text, encoding='utf-8')


def overlay_manifests(city_dir):
    """Read only explicitly declared overlays; never infer a ready region."""
    result = []
    for path in sorted(Path(city_dir).glob('*/overlay.json')):
        record = read(path)
        if record.get('schemaVersion') != SCHEMA:
            raise ValueError(f'{path}: invalid city landmark overlay schema')
        if (path.parent / 'manifest.json').exists():
            raise ValueError(f'{path}: a city overlay cannot also be a standalone region')
        if not record.get('id', '').endswith('/' + path.parent.name):
            raise ValueError(f'{path}: overlay ID does not match its storage folder')
        refinement = record.get('refinement', {})
        if record.get('status') != 'in-progress' or refinement.get('incomplete') is not True:
            raise ValueError(f'{path}: incomplete city overlay must not claim ready publication')
        result.append(record)
    return result


def sync_city_overlays(city_dir, now_iso=None, sync_callback=None):
    """Reuse the exact region photographic/geometry quality classification."""
    city_dir = Path(city_dir)
    now_iso = now_iso or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if sync_callback is None:
        from sync_building_provenance import sync_region_building_dir
        sync_callback = sync_region_building_dir
    result = []
    for record in overlay_manifests(city_dir):
        folder = city_dir / record['id'].split('/')[-1]
        registry = read(folder / record['layers']['landmarks'])
        entries = registry.get('landmarks', [])
        if any(entry.get('category') in {'archaeological-site', 'terrain'} and
               entry.get('countsTowardBuildingCoverage') is not False for entry in entries):
            raise ValueError(f'{folder}: archaeological/terrain landmarks must not count as buildings')
        stats = record.setdefault('stats', {})
        stats['landmarksCount'] = len(entries)
        stats['landmarkBuildingsCount'] = sum(
            entry.get('countsTowardBuildingCoverage') is not False
            and entry.get('category', '').lower() not in {'bridge', 'ship', 'vessel', 'sculpture'}
            for entry in entries)
        record = sync_callback(folder, now_iso, record)
        denominator = record['refinement'].get('denominatorBuildingPolygonParts', 0)
        verified = record['stats'].get('recentPhotoVerifiedBuildingCount', 0)
        record['refinement']['verifiedBuildings'] = verified
        record['refinement']['verifiedRatio'] = verified / denominator if denominator else 0
        save(folder / 'overlay.json', record)
        result.append(record)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city-dir', type=Path, default=Path('asia/china/zhejiang/hangzhou'))
    args = parser.parse_args()
    result = sync_city_overlays(args.city_dir)
    print(json.dumps({'city': str(args.city_dir), 'inProgressLandmarkOverlays': len(result)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
