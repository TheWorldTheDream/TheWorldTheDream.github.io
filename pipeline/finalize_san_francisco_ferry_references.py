#!/usr/bin/env python3
"""Merge source height evidence and keep photo license categories explicit."""
import collections
import json
from pathlib import Path
from gltf_util import REPO_ROOT

ROOT = REPO_ROOT / 'north-america/united-states/california/san-francisco/ferry-building'
SOURCE = REPO_ROOT / 'raw-sources/san-francisco/ferry-building/osm/height-overrides.json'
REFERENCES = ROOT / 'building/references'


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    reviewed = json.loads((REFERENCES / 'reviewed.json').read_text())
    styles = json.loads((REFERENCES / 'style-overrides.json').read_text())
    for key, value in json.loads(SOURCE.read_text())['overrides'].items():
        styles['overrides'].setdefault(key, {}).update(value)
    counts = collections.Counter(a['archetype'] for a in styles['overrides'].values() if 'archetype' in a)
    styles['summary'] = {
        'totalOverrides': len(styles['overrides']),
        'byArchetype': dict(counts),
        'heightOnlyOverrides': len(styles['overrides']) - sum(counts.values()),
    }
    save(REFERENCES / 'style-overrides.json', styles)
    scouted = json.loads((REFERENCES / 'scouted-references.json').read_text())
    for landmark in scouted['landmarks']:
        views = [reviewed['photos'][key] for key in reviewed['landmarkViews'][landmark['id']]]
        landmark['wikimediaCommonsPhotos'] = [view for view in views if 'commons.wikimedia.org' in view['descriptionUrl'] and not view['license'].startswith('Reference-only')]
        landmark['publicArchivePhotos'] = [view for view in views if 'loc.gov' in view['descriptionUrl']]
        landmark['professionalPhotoReferences'] = [view for view in views if view['license'].startswith('Reference-only')]
    save(REFERENCES / 'scouted-references.json', scouted)


if __name__ == '__main__':
    main()
