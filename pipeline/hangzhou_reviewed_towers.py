"""Join independently reviewed towers to typed OSM IDs or registered site plans.

Counts are derived from the current dossiers. The JS validation gate checks
capture dates and geometry budgets against the release date separately.
"""
from hashlib import sha256
import json

from shapely.geometry import Point, shape


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def reviewed_towers(city):
    result = {}
    seen = set()
    shapes = []
    for path in sorted(city.glob('*/building/tall-building-inventory.json')):
        region = path.parent.parent
        assets = read(region / 'landmarks/registry.json')['landmarks']
        by_id = {item['id']: item for item in assets}
        for tower in read(path)['buildings']:
            slug = tower['landmarkId']
            item = by_id[slug]
            dossier = read(region / 'building' / (slug + '.json'))
            audit = dossier['architecturalAudit']
            identity = item.get('independentBuildingId')
            digest = sha256((region / item['file']).read_bytes()).hexdigest()
            if (dossier.get('qualityStatus') != 'verified-recent' or
                    not audit.get('recentPhotoVerified') or not item.get('countsTowardBuildingCoverage', True) or
                    audit.get('photoReviewedSha256') != digest or dossier['modelArtifact']['sha256'] != digest or
                    not identity or not tower.get('heightUrl', '').startswith('https://') or
                    tower['heightM'] < 100 or abs(item['heightM'] - tower['heightM']) > 2 or
                    item.get('tallBuildingRank') != tower['rank']):
                continue
            ids = tower.get('sourceIds', [])
            replacements = {str(i).split('/')[-1] for i in item.get('replacesOsmIds', [])}
            site = tower.get('sitePlan')
            if site:
                if (ids or replacements or site != item.get('sitePlan') or site != audit.get('siteRegistration')
                        or site.get('sourceType') != 'dimensioned-site-plan' or site.get('sourcePartId') != identity
                        or site.get('sourceUrl') not in audit.get('referenceSources', [])):
                    raise ValueError(f'Unmatched dimensioned tower plan for {slug}')
                footprint = shape(site['sourceFootprint'])
                if (footprint.geom_type != 'Polygon' or not footprint.is_valid or
                        not footprint.contains(Point(item['lon'], item['lat'])) or
                        any(footprint.equals(other) for other in shapes)):
                    raise ValueError(f'Invalid or repeated tower outline for {slug}')
                shapes.append(footprint)
            elif not ids or any(sid.split('/')[-1] not in replacements for sid in ids):
                raise ValueError(f'Unmatched tower footprint for {slug}')
            if identity in seen or slug in result:
                raise ValueError(f'Repeated tower identity for {slug}')
            seen.add(identity)
            result[slug] = tower
    return result
