"""Check actual serialized Hangzhou assets, not just the modelling functions."""
from collections import defaultdict
from hashlib import sha256
import unittest

import numpy as np

from build_hangzhou_shixin import DISTRICT, read, geometry_stats, definitions
from build_region import LocalENU
from hangzhou_reviewed_towers import reviewed_towers
from test_hangzhou_west import primitives, ray


def mesh(path):
    return np.concatenate([p for _, p, _ in primitives(path)])


def sample(target, origin, group):
    east, south = LocalENU(origin['lon'], origin['lat']).to_xz(target['lon'], target['lat'])
    return ray(group, east, south, 1)


class Shixin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = definitions()
        cls.rows = {r['id']: r for r in read(DISTRICT/'landmarks/registry.json')['landmarks']}
        cls.owners = defaultdict(list)
        for lm in cls.rows.values():
            for key in lm.get('replacesOsmIds', []):
                cls.owners[str(key).split('/')[-1]].append(lm['id'])

    def test_verified_sources_and_heights(self):
        all_towers = reviewed_towers(DISTRICT.parent)
        for s in self.spec:
            lm = self.rows[s.id]
            path = DISTRICT/lm['file']
            dossier = read(DISTRICT/'building'/(s.id+'.json'))
            audit = dossier['architecturalAudit']
            for key in s.keys:
                self.assertEqual(self.owners[key], [s.id])
            self.assertEqual(lm['cutoutRadiusM'], 0)
            self.assertEqual(dossier['location']['replacesOsmIds'], list(s.keys))
            self.assertAlmostEqual(geometry_stats(path)[0], s.height, delta=.5)
            self.assertEqual(lm['countsTowardBuildingCoverage'], s.independent)
            self.assertEqual(dossier['qualityStatus'] == 'verified-recent', bool(s.photos))
            if not s.photos:
                continue
            self.assertEqual(audit['photoReviewedSha256'], sha256(path.read_bytes()).hexdigest())
            self.assertLessEqual(lm['stats']['primitives'], 16)
            for label in audit['materialIds']:
                self.assertFalse(label.startswith('mat_facade_'), label)
            if s.rank is not None:
                self.assertEqual(all_towers[s.id]['rank'], s.rank)
                self.assertGreaterEqual(dossier['modelArtifact']['triangles'], 25000)

    def test_separate_tower_openings(self):
        for slug, ids in [
            ('hz-mega-xiaoshan-184-581811454', [920617152, 920617153]),
            ('hz-mega-xiaoshan-027-1444652623', [1444652622]),
        ]:
            lm = self.rows[slug]
            triangles = mesh(DISTRICT/lm['file'])
            for oid in ids:
                tower = self.rows[self.owners[str(oid)][0]]
                self.assertFalse(len(sample(tower, lm, triangles)), oid)
                self.assertTrue(len(sample(tower, tower, mesh(DISTRICT/tower['file']))), oid)

    def test_no_second_mass_and_matching_distant_skyline(self):
        # These six ways have no source height. They used to stream in
        # as houses. Compare the standalone, city district, and city tile.
        ids = [1089987749, 1089987750, 1444652619, 1444652620, 1444652621, 1444652622]
        metro = read(DISTRICT.parent/'metro.json')
        origin = read(DISTRICT/'manifest.json')['origin']
        tile = next(t for t in metro['contextTiles'] if t['id'] == 'r2c4')
        for low, mid, anchor in [
            ('xiaoshan/buildings/low.glb', 'xiaoshan/buildings/mid.glb', origin),
            ('metro/districts/xiaoshan-low.glb', 'metro/districts/xiaoshan-mid.glb', origin),
            (tile['layers']['buildings']['low'], tile['layers']['buildings']['mid'], tile['origin'])
        ]:
            far = mesh(DISTRICT.parent/low)
            context = mesh(DISTRICT.parent/mid) if mid else None
            for oid in ids:
                lm = self.rows[self.owners[str(oid)][0]]
                if context is not None:
                    self.assertFalse(len(sample(lm, anchor, context)), (mid, oid))
                y = sample(lm, anchor, far)
                self.assertTrue(len(y), (low, oid))
                self.assertAlmostEqual(y[-1]-lm['baseAltM'], lm['heightM'], delta=1.8,
                                       msg=f'{low} {oid}')

    def test_skylines_clear_of_speculative_roof_boxes(self):
        for s in self.spec:
            if not s.id.startswith('hangzhou-skp-'):
                continue
            lm = self.rows[s.id]
            tris = mesh(DISTRICT/lm['file'])
            height = sample(lm, lm, tris)
            self.assertLess(max(height), lm['heightM']-6.)
            self.assertGreater(max(height), lm['heightM']-13.)


if __name__ == '__main__':
    unittest.main()
