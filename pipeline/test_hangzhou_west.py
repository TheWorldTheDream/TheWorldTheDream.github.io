"""Regression checks on the serialized models in the unified Hangzhou scene."""
import json
import unittest

import numpy as np

from hangzhou_west.geometry import REGION, ROTATE, LocalENU
from hangzhou_west.models import ASSETS, anchor
from hangzhou_west.evidence import audit
from hangzhou_west import efc, efc_live
from compact_context_colors import unpack_glb


def primitives(path):
    doc, buffers = unpack_glb(path.read_bytes())
    def arr(index, n):
        meta = doc['accessors'][index]
        dtype = {5123: '<u2', 5125: '<u4', 5126: '<f4'}[meta['componentType']]
        return np.frombuffer(buffers[meta['bufferView']], dtype=dtype).reshape(-1, n)
    for part in doc['meshes'][0]['primitives']:
        mat = doc['materials'][part['material']]
        idx = arr(part['indices'], 3)
        yield mat, arr(part['attributes']['POSITION'], 3)[idx], arr(part['attributes']['NORMAL'], 3)[idx]


def faces(key):
    rotation = efc.rotation(efc.SITES[key][2]) if key in efc.SITES else ROTATE
    return np.concatenate([p for _, p, _ in primitives(REGION/'landmarks'/(ASSETS[key].slug+'.glb'))]) @ rotation.T


def ray(tri, u, v, axis):
    i, j = [k for k in range(3) if k != axis]
    a, b, c = tri.transpose(1, 0, 2)
    b, c = b - a, c - a
    du, dv = u - a[:, i], v - a[:, j]
    det = b[:, i]*c[:, j] - b[:, j]*c[:, i]
    with np.errstate(divide='ignore', invalid='ignore'):
        s = (du*c[:, j] - dv*c[:, i])/det
        t = (dv*b[:, i] - du*b[:, j])/det
        valid = (abs(det) > 1e-9) & (s >= 0) & (t >= 0) & (s+t <= 1)
        return np.sort((a[:, axis]+s*b[:, axis]+t*c[:, axis])[valid])


def roads_at_efc():
    manifest = json.loads((REGION.parent/'metro.json').read_text())
    tile = next(t for t in manifest['contextTiles'] if t['id'] == 'r2c2')
    local = LocalENU(tile['origin']['lon'], tile['origin']['lat'])
    x, z = local.to_xz(efc.GRID.lon0, efc.GRID.lat0)
    scale = np.array([efc.GRID.m_per_lon/local.m_per_lon, 1., efc.GRID.m_per_lat/local.m_per_lat])
    road = REGION.parent/tile['layers']['roads']
    parts = []
    for _, p, _ in primitives(road):
        near = np.any((np.abs(p[:, :, 0]-x) < 260) & (np.abs(p[:, :, 2]-z) < 180), axis=1)
        parts.append(((p[near] - [x, efc.DATUM, z]) * scale) @ efc.rotation(efc.GRID_ANGLE).T)
    return np.concatenate(parts)


class HangzhouWest(unittest.TestCase):
    def test_registered_geometry(self):
        registry = json.loads((REGION/'landmarks/registry.json').read_text())
        entries = {row['id']: row for row in registry['landmarks']}
        for key, asset in ASSETS.items():
            entry = entries[asset.slug]
            with self.subTest(name=key):
                np.testing.assert_allclose([entry['lon'], entry['lat'], entry['baseAltM']],
                                           anchor(key), rtol=0, atol=1e-8)
                tops, bottoms = [], []
                for mat, tri, nor in primitives(REGION/entry['file']):
                    tops.append(tri[:, :, 1].max())
                    bottoms.append(tri[:, :, 1].min())
                    n = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
                    self.assertTrue((np.linalg.norm(n, axis=1) > 1.e-7).all())
                    self.assertTrue((np.einsum('ij,ikj->ik', n, nor) >= 0).all())
                    self.assertIn('nightGain', mat['extras'])
                self.assertAlmostEqual(max(tops), asset.height, delta=.20)
                self.assertTrue(-3. <= min(bottoms) <= -2.)

    def test_solar_modules_are_individual_unlit_quads(self):
        mats = list(primitives(REGION/'landmarks/hangzhou-west-station.glb'))
        [(mat, tri)] = [(mat, p) for mat, p, _ in mats if mat['extras']['finish'] == 'cell']
        self.assertEqual(len(tri), 2*7540)
        self.assertEqual(mat['extras']['nightGain'], 0)
        n = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
        self.assertAlmostEqual(np.linalg.norm(n, axis=1).sum()/2, 14988., delta=1.)

    def test_cloud_gate_and_arch_are_open(self):
        gate, a, b = faces('gate'), faces('A'), faces('B')
        for x in (-8.3, .4, 7.1):
            for y in (9., 23., 38.):
                self.assertEqual(len(ray(gate, x, y, 2)), 0)
            self.assertGreater(len(ray(gate, x, 67., 2)), 0)
        for y in (289., 296., 305.):
            self.assertEqual(len(ray(a, 1.74, y, 2)), 0)
        self.assertGreater(len(ray(a, 1.74, 275., 2)), 0)
        self.assertGreater(len(ray(b, 1.74, 295., 2)), 0)

    def test_jingxing_road_passes_below_both_walkways(self):
        roads, live = roads_at_efc(), faces('live')
        # OSM ways 500004964 and 1078199630, rounded metre coordinates
        # on the local EFC grid. Check the actual compiled road elevation.
        for zs, xs in [([-25.22, 40.42, 97.23], [33.98, 35.66, 36.75]),
                       ([-24.09, 40.81, 97.83], [44.56, 47.06, 49.40])]:
            for z in (7., 9., 12., 20.4, 30.35, 41.9, 50.3):
                x = np.interp(z, zs, xs)
                street, soffit = ray(roads, x, z, 1), ray(live, x, z, 1)
                self.assertTrue(len(street) and len(soffit))
                self.assertGreater(min(soffit)-max(street), 4.85)

    def test_apartment_lobbies_cut_out_of_retail_base(self):
        live = faces('live')
        for key in ('T1', 'T3'):
            apartment = faces(key)
            width, depth = efc_live.BLOCKS[key]
            # Vertical lines through the centre and four sides must see a
            # separate building with a recessed roof, never another mall lid.
            for x, z in efc.place(key, [(0, 0), (width*.38, 0), (-width*.38, 0),
                                        (0, depth*.38), (0, -depth*.38)]):
                self.assertFalse(len(ray(live, x, z, 1)), (key, x, z))
            self.assertGreater(max(ray(apartment, .26, .33, 1)), 94.)
            # Inspect actual geometry at one room and its projecting fin.
            window = max(ray(apartment, .73, 13.63, 2))
            lip = max(ray(apartment, .73, 12.39, 2))
            self.assertGreater(lip-window, .52)
            # The low entrance step and raised soffit have a clear air gap.
            heights = ray(apartment, width/2+2.63, .51, 1)
            self.assertTrue(np.any(heights < .51) and np.any(heights > 7.))
            self.assertFalse(np.any((heights > .75) & (heights < 7.)))

    def test_north_apartment_matches_both_exterior_sightlines(self):
        # Calibrate each view using only the two distant corners. Project
        # the independent foreground corner as an identification check.
        match = audit('T8')['photoMatch']
        self.assertEqual(match['footprint'], 'way/'+str(ASSETS['T8'].osm[0]))
        points = np.array([*match['controlEastSouthM'], match['northwestEastSouthM']])
        for view in match['views']:
            x, z = (points - view['cameraEastSouthM']).T
            angles = np.arctan2(x, -z)
            f = view['equivalentFocalLengthMm']*1600/np.hypot(24, 36)
            yaw = (angles[:2]-np.arctan((np.array(view['controlPx'])-640)/f)).mean()
            u = 640+f*np.tan(angles-yaw)
            np.testing.assert_allclose(u[:2], view['controlPx'], atol=14)
            self.assertAlmostEqual(u[-1], view['predictedPx'], delta=.1)
            self.assertAlmostEqual(u[-1], view['observedPx'], delta=3.)
        # Use the actual placed tower as well as the photographic model.
        w, d = efc_live.BLOCKS['T8']
        x, z = efc.place('T8', [(-w/2, -d/2)])[0]
        e, _, s = np.array([x, 0., z]) @ efc.rotation(efc.GRID_ANGLE)
        lon = efc.GRID.lon0 + e/efc.GRID.m_per_lon
        lat = efc.GRID.lat0 - s/efc.GRID.m_per_lat
        origin = match['originWgs84']
        placed = np.array([lon-origin[0], origin[1]-lat])*match['metresPerDegree']
        np.testing.assert_allclose(placed, points[-1], atol=.65)

    def test_t8_recess_and_overhang_clear_the_retail_roof(self):
        tower, retail = faces('T8'), faces('live')
        # Y groove at the north end opens above the continuous lower slot.
        reveal = lambda x, y: min(ray(tower, x, y, 2))
        self.assertGreater(reveal(.17, 117.)-reveal(5., 117.), .54)
        self.assertGreater(reveal(5., 148.)-reveal(9., 148.), .54)
        for x, z in efc.place('T8', [(0., 0.), (7., 17.), (-11., 18.)]):
            self.assertFalse(len(ray(retail, x, z, 1)))
        for east, south in [(-13., 2.), (-13., 28.), (-15., 25.)]:
            x, z = efc.place('T8', [(east, south)])[0]
            roof = max(ray(retail, x, z, 1))
            wing = min(ray(tower, east, south, 1))
            self.assertGreater(wing-roof, 1.)
            self.assertLess(wing-roof, 2.)

    def test_apartment_canopies_clear_the_east_lane(self):
        road = roads_at_efc()
        # The shared lane bends around T3. Use points interpolated from the
        # source road and check the exported street and each installed shell.
        cuts = [('T1', 211.26, 18.9), ('T3', 208.05, -45.1), ('live', 211.52, 25.6)]
        for key, x, z in cuts:
            self.assertTrue(len(ray(road, x, z, 1)), key)
            local = (np.array([x, 0., z])-np.array([efc.SITES[key][0], 0., efc.SITES[key][1]]))
            local = local @ efc.rotation(efc.GRID_ANGLE-efc.SITES[key][2])
            self.assertFalse(len(ray(faces(key), local[0], local[2], 1)), key)

    def test_both_low_layers_retain_every_streamed_model(self):
        expected = {a.slug for a in ASSETS.values()}
        for ref in ('metro/r2c2/buildings/low.glb', 'metro/overlays/yuhang-low.glb'):
            data, _ = unpack_glb((REGION.parent/ref).read_bytes())
            prefix = 'landmark_proxy__'
            names = [m['name'][len(prefix):] for m in data['materials'] if m['name'].startswith(prefix)]
            self.assertCountEqual(names, expected)


if __name__ == '__main__':
    unittest.main()
