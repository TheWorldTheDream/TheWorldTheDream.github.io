"""Regression checks for city ownership and the serialized Olympic Stadium."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from shapely.geometry import box, mapping

from build_hangzhou_metro_context import CITY, LocalENU, attach_landmark_parts
from test_hangzhou_west import primitives


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class StadiumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = CITY / 'binjiang'
        cls.city = read(CITY / 'metro.json')
        registry = read(root / 'landmarks/registry.json')
        cls.stadium = next(r for r in registry['landmarks'] if r['id'] == 'olympic-big-lotus')
        cls.meshes = list(primitives(root / cls.stadium['file']))

    def test_cross_boundary_claim_requires_evidence(self):
        def feature(poly, district='owner'):
            return {'properties': {'sourceDistricts': [district]}, 'geometry': mapping(poly)}

        anchor = ('relation', 1, 0, 0)
        part = ('way', 2, 0, 2.1)
        entries = {
            anchor: feature(box(-3, -3, 3, 3)), part: feature(box(-1, 2, 1, 2.2)),
            ('way', 3, 0, 3.1): feature(box(-1, 2.5, 1, 3.7)),  # protruding neighbour
            ('way', 4, 0, 2.2): feature(box(-1, 2, 1, 2.4), 'other'),
            ('way', 5, 0, 2.3): feature(box(-1, 2, 1, 2.6)),  # unclaimed
            ('relation', 6, 0, 2.4): feature(box(-1, 2, 1, 2.8)),
            ('way', 6, 0, 2.5): feature(box(-1, 2, 1, 3)),  # ambiguous bare ID
        }
        owners, kept = {anchor: 'owner'}, {'owner': [entries[anchor]]}
        registry = {'landmarks': [{'replacesOsmIds': ['1', 'way/2', '3', '4', '6']}]}
        with patch('build_hangzhou_metro_context.read', return_value=registry):
            attach_landmark_parts(entries, {'owner': {'bounds': [-2,-2,2,2]}}, owners, kept)
        self.assertEqual(set(owners), {anchor, part})
        self.assertEqual(kept['owner'], [entries[anchor], entries[part]])

    def test_context_excludes_northern_arc(self):
        city = self.city
        tile = next(t for t in city['contextTiles'] if t['id'] == 'r2c4')
        enu = LocalENU(tile['origin']['lon'], tile['origin']['lat'])
        x, z = enu.to_xz(self.stadium['lon'], self.stadium['lat'])
        parts = city['districtLayers']['binjiang']['crossBoundaryParts']
        ids = {str(k).split('/')[-1] for k in self.stadium['replacesOsmIds']}
        self.assertEqual(len(set(parts)), 16)
        self.assertTrue(all(k.split('/')[-1] in ids for k in parts))
        # Compare final meshes in metres, independent of ownership metadata.
        for lod in ('low', 'mid'):
            count = 0
            for _, tri, _ in primitives(CITY / tile['layers']['buildings'][lod]):
                pos = tri.reshape(-1, 3)
                inside = ((pos[:, 0]-x)/135)**2 + ((pos[:, 2]-z)/160)**2 < 1
                count += np.count_nonzero(inside & (pos[:, 2] < z-40) & (pos[:, 1] > 16))
            if lod == 'low':
                self.assertGreater(count, 0)
            else:
                self.assertEqual(count, 0)
        stats = city['stats']
        self.assertEqual(stats['contextBuildingsCount']+stats['districtFootprints'], stats['buildingsCount'])

    def test_track_seating_and_canopy(self):
        layers = {m['name']: p for m, p, _ in self.meshes}
        track = layers['olympic_running_track']
        turf = layers['fifa_soccer_pitch']
        self.assertAlmostEqual(float(np.ptp(track[:, :, 1])), 0)
        self.assertAlmostEqual(float(turf[0, 0, 1]), float(track[0, 0, 1]))
        self.assertGreater(np.ptp(track[:, :, 2]), 178)
        self.assertGreater(np.ptp(track[:, :, 0]), 94)
        for surface in (track, turf, layers['olympic_seating_rows']):
            a, b, c = surface.transpose(1, 0, 2)
            # Projected winding of every horizontal tread faces into the bowl.
            projected = np.cross(b-a, c-a)[:, 1]
            self.assertGreater(projected.sum(), 1000)
            self.assertGreaterEqual(projected.min(), -.003)
        shell = layers['mat_shell_ptfe_perforated']
        self.assertAlmostEqual(float(shell[:, :, 1].max()), 59.4, places=3)
        self.assertAlmostEqual(float(np.ptp(shell[:, :, 0])), 285, delta=3)
        self.assertAlmostEqual(float(np.ptp(shell[:, :, 2])), 333, delta=4)
        self.assertGreaterEqual(len(self.meshes), 5)
        self.assertLessEqual(len(self.meshes), 16)
        self.assertLessEqual(sum(len(p) for _,p,_ in self.meshes), 160000)


if __name__ == '__main__':
    unittest.main()
